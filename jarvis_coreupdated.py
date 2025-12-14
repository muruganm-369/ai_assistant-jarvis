import os
import glob
import re
import time
import queue
import json
import subprocess
import threading
import sqlite3
import webbrowser
from typing import Optional, Dict
from datetime import datetime, timedelta

import speech_recognition as sr
import pyttsx3
import pyautogui
import google.generativeai as genai
from PyQt5.QtCore import QObject, pyqtSignal, QTimer

from local_agent import LocalAgent
from screen_vision import ScreenVision

# =========================================================
# CONFIGURATION (SAFE FOR GITHUB)
# =========================================================

# Gemini API key should be set as an environment variable
# Example (Windows):
# setx GEMINI_API_KEY "your_api_key_here"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

DB_PATH = "jarvis_memory.db"

# Optional database helper
try:
    from database import get_jarvis_response
except Exception:
    get_jarvis_response = None


# =========================================================
# JARVIS CORE
# =========================================================

class JarvisCore(QObject):
    response_generated = pyqtSignal(str)
    reminder_alert = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        print("🔹 JarvisCore initialized")

        # Database
        self._init_memory_db()

        # Core services
        self.screen_vision = ScreenVision()
        self.local_agent = LocalAgent(self.conn)

        # TTS
        self.engine: Optional[pyttsx3.Engine] = None
        self._tts_queue: "queue.Queue[str]" = queue.Queue()
        self._tts_stop = threading.Event()

        # States
        self.listening = False
        self.first_boot = True
        self.silent_mode = False

        # Reminder polling
        self.reminder_timer = QTimer(self)
        self.reminder_timer.timeout.connect(self._check_reminders_loop)
        self.reminder_timer.start(5000)

        QTimer.singleShot(1500, self.load_heavy_services)

    # =====================================================
    # DATABASE
    # =====================================================

    def _init_memory_db(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_text TEXT,
                assistant_text TEXT,
                timestamp REAL
            )
        """)
        self.conn.commit()

    def save_memory(self, user_text: str, assistant_text: str):
        try:
            self.cursor.execute(
                "INSERT INTO memory VALUES (NULL, ?, ?, ?)",
                (user_text, assistant_text, time.time())
            )
            self.conn.commit()
        except Exception as e:
            print("Memory save error:", e)

    def get_recent_memory(self, limit: int = 5) -> str:
        try:
            self.cursor.execute(
                "SELECT user_text, assistant_text FROM memory ORDER BY id DESC LIMIT ?",
                (limit,)
            )
            rows = self.cursor.fetchall()[::-1]
            return "\n".join(
                f"User: {u}\nJarvis: {a}" for u, a in rows
            )
        except Exception:
            return ""

    # =====================================================
    # REMINDERS
    # =====================================================

    def _check_reminders_loop(self):
        now = datetime.now()
        triggered = []

        for reminder in self.local_agent.reminders:
            try:
                target = datetime.strptime(
                    f"{reminder['date_str']} {reminder['time_str']}",
                    "%Y-%m-%d %I:%M %p"
                )
                if now >= target:
                    msg = f"🚨 Reminder: {reminder['message']}"
                    self.speak_and_display(msg)
                    self.reminder_alert.emit(msg)
                    triggered.append(reminder)
            except Exception:
                pass

        for r in triggered:
            self.local_agent.reminders.remove(r)

    # =====================================================
    # SERVICES
    # =====================================================

    def load_heavy_services(self):
        try:
            self.engine = pyttsx3.init()
            self.engine.setProperty("rate", 170)
            threading.Thread(target=self._tts_worker, daemon=True).start()
        except Exception as e:
            print("TTS error:", e)

        try:
            self.recognizer = sr.Recognizer()
            self.mic = sr.Microphone()
        except Exception as e:
            print("Mic error:", e)

        if self.first_boot:
            self.speak_and_display("Systems online. Jarvis is ready.")
            self.first_boot = False

    # =====================================================
    # TEXT TO SPEECH
    # =====================================================

    def _tts_worker(self):
        while not self._tts_stop.is_set():
            try:
                text = self._tts_queue.get(timeout=0.1)
                if self.engine:
                    self.engine.say(text)
                    self.engine.runAndWait()
            except queue.Empty:
                continue

    def _clean_text_for_tts(self, text: str) -> str:
        text = re.sub(r'```.*?```', '', text, flags=re.DOTALL)
        text = re.sub(r'[\*_#~]', '', text)
        return re.sub(r'\s+', ' ', text).strip()

    def speak_and_display(self, text: str):
        if not text:
            return
        self.response_generated.emit(text)
        if not self.silent_mode:
            self._tts_queue.put(self._clean_text_for_tts(text))

    # =====================================================
    # LISTENING
    # =====================================================

    def start_listening(self):
        if self.listening:
            return
        self.listening = True
        threading.Thread(target=self._listen_loop, daemon=True).start()

    def stop_listening(self):
        self.listening = False

    def _listen_loop(self):
        while self.listening:
            try:
                with self.mic as source:
                    audio = self.recognizer.listen(source, phrase_time_limit=8)
                command = self.recognizer.recognize_google(audio)
                self.response_generated.emit(f"You: {command}")
                self.handle_command(command)
            except Exception:
                pass

    # =====================================================
    # GEMINI AI
    # =====================================================

    def respond_with_gemini(self, user_text: str):
        if not GEMINI_API_KEY:
            self.speak_and_display("AI service is not configured.")
            return

        try:
            history = self.get_recent_memory()
            prompt = f"{history}\nUser: {user_text}\nJarvis:"
            model = genai.GenerativeModel("models/gemini-2.5-flash")
            response = model.generate_content(prompt)
            answer = response.text if hasattr(response, "text") else str(response)
            self.speak_and_display(answer)
            self.save_memory(user_text, answer)
        except Exception as e:
            self.speak_and_display("AI response failed.")
            print("Gemini error:", e)

    # =====================================================
    # COMMAND HANDLER
    # =====================================================

    def handle_command(self, command: str):
        if not command:
            return

        if get_jarvis_response:
            db_reply = get_jarvis_response(command.lower())
            if db_reply:
                self.speak_and_display(db_reply)
                return

        local_result = self.local_agent.process(command)

        if isinstance(local_result, dict):
            self._execute_local_action(local_result)
        elif isinstance(local_result, str):
            self.speak_and_display(local_result)
        else:
            self.respond_with_gemini(command)

    # =====================================================
    # LOCAL ACTIONS
    # =====================================================

    def _execute_local_action(self, action: Dict):
        act = action.get("action")
        target = action.get("target", "")

        try:
            if act == "open_app":
                webbrowser.open(target)
                self.speak_and_display(f"Opening {target}")
            elif act == "type":
                pyautogui.typewrite(target, interval=0.03)
            else:
                self.speak_and_display("Unknown action.")
        except Exception as e:
            self.speak_and_display("Action failed.")
            print(e)

    # =====================================================
    # SHUTDOWN
    # =====================================================

    def shutdown(self):
        self._tts_stop.set()
        self.reminder_timer.stop()
        if self.conn:
            self.conn.close()
        print("Jarvis shutdown complete.")
