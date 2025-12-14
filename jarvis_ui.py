import sys, random
from PyQt5.QtWidgets import (
    QApplication, QWidget, QPushButton, QLineEdit, QGraphicsDropShadowEffect, 
    QTextEdit, QVBoxLayout
)
from PyQt5.QtCore import Qt, QTimer, QPoint, QThread, pyqtSignal
from PyQt5.QtGui import QPainter, QColor, QPen, QRadialGradient, QFont, QCursor, QTextOption

# --- MOCK JARVIS CORE (Required for UI to run without external dependencies) ---
class JarvisCore(QWidget):
    response_generated = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.is_listening = False

    def handle_command(self, command: str):
        print(f"Core received: {command}")
        # Simulate processing time
        QTimer.singleShot(1500, lambda: self._generate_response(command))

    def _generate_response(self, command: str):
        if "time" in command.lower():
            reply = f"The current system time is {QPoint.current().x()}:{QPoint.current().y()} (Simulated). Priority status nominal."
        elif "status" in command.lower():
            reply = "All core systems are fully operational and awaiting further instruction."
        elif "code" in command.lower() or "python" in command.lower():
            # Simulated code response for the right block, formatted with 
            code_response = (
                "Understood. Initiating code generation now.\n"
                "The following code block has been prepared:\n\n"
                "                "# This code calculates the 10th Fibonacci number\n"
                "def calculate_fibonacci(n):\n"
                "    a, b = 0, 1\n"
                "    for _ in range(n):\n"
                "        a, b = b, a + b\n"
                "    return a\n\n"
                "result = calculate_fibonacci(10)\n"
                "print(f'The 10th Fibonacci number is: {result}')\n"
                "```\n"
                "Execution complete. Do you require deployment assistance?"
            )
            reply = code_response
        else:
            reply = f"Acknowledged: '{command}'. Processing query with standard parameters. Please wait..."
        self.response_generated.emit(reply)

    def start_listening(self):
        self.is_listening = True
        self.response_generated.emit("Listening Mode Activated. Speak your command now.")

    def stop_listening(self):
        if self.is_listening:
            self.is_listening = False
            self.response_generated.emit("Listening terminated. Analyzing buffer.")
# --- END MOCK CORE ---


# 🧠 Worker thread to handle commands safely
class CommandWorker(QThread):
    finished_signal = pyqtSignal()
    error_signal = pyqtSignal(str)

    def __init__(self, jarvis_core: JarvisCore, command: str):
        super().__init__()
        self.jarvis = jarvis_core
        self.command = command

    def run(self):
        try:
            self.jarvis.handle_command(self.command)
        except Exception as e:
            self.error_signal.emit(str(e))
        finally:
            self.finished_signal.emit()


class JarvisUI(QWidget):
    # --- Theme Definitions ---
    THEMES = {
        'blue': {
            'name': 'CYAN REACTOR',
            'primary_hex': '#00FFFF', # Cyan
            'primary_qcolor_220': QColor(0, 255, 255, 220),
            'accent_qcolor_180': QColor(0, 200, 255, 180),
            'ring_qcolor_200': QColor(0, 200, 255, 200),
            'grad_color_120': QColor(0, 255, 255, 120),
            'input_bg': 'rgba(0, 30, 50, 200)',
            'thunder_color': QColor(255, 215, 0, 220), # Gold
        },
        'red': {
            'name': 'RED ARC',
            'primary_hex': '#FF0000', # Red
            'primary_qcolor_220': QColor(255, 0, 0, 220),
            'accent_qcolor_180': QColor(255, 80, 80, 180),
            'ring_qcolor_200': QColor(255, 80, 80, 200),
            'grad_color_120': QColor(255, 0, 0, 120),
            'input_bg': 'rgba(50, 10, 0, 200)',
            'thunder_color': QColor(255, 165, 0, 220), # Orange
        }
    }

    def __init__(self, jarvis_core: JarvisCore):
        super().__init__()
        self.jarvis = jarvis_core
        self.theme = 'blue' # Default theme
        self.theme_colors = self.THEMES[self.theme]

        self.setWindowTitle("J .A .R .V .I .S AI Assistant")
        self.setGeometry(200, 100, 1000, 700)
        self.setStyleSheet("background-color: #0b0f1a; border-radius: 20px;")

        # Animation state
        self.angle = 0
        self.user_angle = 0
        self.pulse = 0
        self.pulse_dir = 1
        self.thunder_top = self.generate_thunder_path()
        self.thunder_bottom = self.generate_thunder_path()
        self.mask_open = 500
        self.opacity = 0

        # Manual interaction state
        self.dragging_rotate = False
        self.dragging_move = False
        self.last_mouse_pos = QPoint(0, 0)
        self.center_dx = 0
        self.center_dy = 0

        # Status ring state
        self.status = "idle"  # idle, listening, processing, error

        # Typing state for split output
        self.current_text = ""
        self.char_index = 0
        self.current_code = ""
        self.code_index = 0

        # 🔗 connect UI to core signal
        self.jarvis.response_generated.connect(self.show_jarvis_reply)

        self._setup_ui_elements()

        # Typing effect
        self.type_timer = QTimer()
        self.type_timer.timeout.connect(self.type_next_char)

        # Animation timer
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.updateAnimation)
        self.timer.start(30)

        # Initial Greeting
        self.show_jarvis_reply(f"Hello Mighty, UI is online. Theme set to {self.theme_colors['name']}. How can I help?")

    def _setup_ui_elements(self):
        # --- THEME TOGGLE BUTTON (MOVED to bottom right) ---
        self.theme_btn = QPushButton("change Theme", self)
        # NEW GEOMETRY: Bottom right, aligned with input block
        self.theme_btn.setGeometry(830, 620, 120, 40) 
        self.theme_btn.clicked.connect(self.toggle_theme)

        theme_glow = QGraphicsDropShadowEffect(self)
        theme_glow.setBlurRadius(20)
        theme_glow.setOffset(0, 0)
        self.theme_btn.setGraphicsEffect(theme_glow)

        # --- INPUT BOX ---
        self.input_box = QLineEdit(self)
        # Position adjusted slightly for theme button space
        self.input_box.setGeometry(250, 620, 400, 40)
        self.input_box.setPlaceholderText("Type your command here… (Enter to send)")
        self.input_box.returnPressed.connect(self.send_text_command)

        # --- MIC ON ---
        self.mic_on_btn = QPushButton("Mic On", self)
        self.mic_on_btn.setGeometry(660, 620, 70, 40)
        self.mic_on_btn.setToolTip("Start voice listening")
        self.mic_on_btn.clicked.connect(self.start_listening_ui)

        # --- MIC OFF ---
        self.mic_off_btn = QPushButton("Mic Off", self)
        self.mic_off_btn.setGeometry(740, 620, 70, 40)
        self.mic_off_btn.setStyleSheet(
            "background-color: rgba(50, 0, 0, 200); border: 1px solid red; border-radius: 8px; color: #ff8080;"
        )
        self.mic_off_btn.setToolTip("Stop voice listening")
        self.mic_off_btn.clicked.connect(self.stop_listening_ui)

        # --- OUTPUT AREA (Left Block - General Text) ---
        self.output_box = QTextEdit(self)
        # NEW GEOMETRY: Reduced width for the left panel
        self.output_box.setGeometry(50, 250, 450, 320) 
        self.output_box.setReadOnly(True)
        self.output_box.setWordWrapMode(QTextOption.WordWrap)

        # Glow effect for output
        output_glow = QGraphicsDropShadowEffect(self)
        output_glow.setBlurRadius(30)
        output_glow.setOffset(0, 0)
        self.output_box.setGraphicsEffect(output_glow)
        
        # --- CODE OUTPUT AREA (Right Block - Code) ---
        self.code_output_box = QTextEdit(self)
        # NEW WIDGET: Right side
        self.code_output_box.setGeometry(600, 250, 350, 320) 
        self.code_output_box.setReadOnly(True)
        self.code_output_box.setPlaceholderText("Code generation area (Right Block)")
        
        # Glow effect for code output
        code_glow = QGraphicsDropShadowEffect(self)
        code_glow.setBlurRadius(30)
        code_glow.setOffset(0, 0)
        self.code_output_box.setGraphicsEffect(code_glow)


        # --- COPY BUTTON (for Left Output) ---
        self.copy_btn = QPushButton("Copy Output", self)
        self.copy_btn.setGeometry(370, 580, 130, 30) # Positioned below the main output
        self.copy_btn.clicked.connect(self.copy_output_text)
        self.copy_btn.setToolTip("Copy the assistant's text reply.")
        
        # --- COPY CODE BUTTON (for Right Output) ---
        self.copy_code_btn = QPushButton("Copy Code", self)
        self.copy_code_btn.setGeometry(820, 580, 130, 30) # Positioned below the code output
        self.copy_code_btn.clicked.connect(self.copy_code_text)
        self.copy_code_btn.setToolTip("Copy the generated code.")

        self._update_theme_styles()

    def _update_theme_styles(self):
        # Update colors from the active theme
        self.theme_colors = self.THEMES[self.theme]
        primary_hex = self.theme_colors['primary_hex']
        input_bg = self.theme_colors['input_bg']

        # 1. Update Input Box
        self.input_box.setStyleSheet(
            f"background-color: {input_bg}; color: {primary_hex}; font-size: 16px;"
            f"border: 2px solid {primary_hex}; border-radius: 10px;"
        )

        # 2. Update Mic On Button
        self.mic_on_btn.setStyleSheet(
            f"background-color: {input_bg}; border: 1px solid {primary_hex}; border-radius: 8px; color: {primary_hex};"
        )

        # 3. Update Output Box Text and Glow (Left)
        output_glow = self.output_box.graphicsEffect()
        output_glow.setColor(QColor(primary_hex))
        self.output_box.setStyleSheet(
            f"color: {primary_hex}; font: 16pt 'Segoe UI'; background: transparent; border: none;"
        )
        
        # 4. Update Code Output Box (Right)
        code_glow = self.code_output_box.graphicsEffect()
        code_glow.setColor(QColor(primary_hex))
        self.code_output_box.setStyleSheet(
            f"color: {primary_hex}; font: 12pt 'Consolas'; background: rgba(0, 0, 0, 150); border: 2px solid {primary_hex}; border-radius: 10px;"
        )

        # 5. Update Theme Button (Color and Glow)
        theme_glow = self.theme_btn.graphicsEffect()
        theme_glow.setColor(QColor(primary_hex))
        self.theme_btn.setStyleSheet(
            f"background-color: {input_bg}; border: 1px solid {primary_hex}; border-radius: 8px; color: {primary_hex};"
            f"font-weight: bold;"
        )
        
        # 6. Update Copy Buttons
        button_style = (
            f"background-color: {input_bg}; border: 1px solid {primary_hex}; border-radius: 8px; color: {primary_hex};"
            f"font-weight: bold; padding: 5px;"
        )
        self.copy_btn.setStyleSheet(button_style)
        self.copy_code_btn.setStyleSheet(button_style)
        
        self.update()

    def copy_output_text(self):
        text = self.output_box.toPlainText()
        QApplication.clipboard().setText(text)
        original_text = self.copy_btn.text()
        self.copy_btn.setText("Copied!")
        QTimer.singleShot(1000, lambda: self.copy_btn.setText(original_text))

    def copy_code_text(self):
        text = self.code_output_box.toPlainText()
        QApplication.clipboard().setText(text)
        original_text = self.copy_code_btn.text()
        self.copy_code_btn.setText("Code Copied!")
        QTimer.singleShot(1000, lambda: self.copy_code_btn.setText(original_text))

    def toggle_theme(self):
        self.theme = 'red' if self.theme == 'blue' else 'blue'
        self._update_theme_styles()
        self.show_jarvis_reply(f"Theme changed to {self.theme_colors['name']}. Visual refresh complete.")


    # --- Reply typing ---
    def show_jarvis_reply(self, raw_text: str):
        self.output_box.clear()
        self.code_output_box.clear()

        # Find code blocks (```)
        parts = raw_text.split('```')
        
        if len(parts) > 1:
            # Code found: Assemble regular text and extract code
            
            # Combine text parts (0, 2, 4, ...)
            text_parts = [parts[i] for i in range(0, len(parts), 2)]
            self.current_text = "\n".join(text_parts).strip()
            
            # Extract code content (1, 3, 5, ...) - Using only the first block for simplicity
            raw_code = parts[1].strip()
            # Try to skip the language tag (e.g., python:Title:path\n)
            first_newline = raw_code.find('\n')
            if first_newline != -1:
                self.current_code = raw_code[first_newline + 1:].strip()
            else:
                self.current_code = raw_code.strip()
        else:
            # No code found, treat as single text block
            self.current_text = raw_text
            self.current_code = ""

        self.char_index = 0
        self.code_index = 0
        self.type_timer.start(50) 

    def type_next_char(self):
        # 1. Typing the main text (Left Block)
        if self.char_index < len(self.current_text):
            self.output_box.insertPlainText(self.current_text[self.char_index])
            self.char_index += 1
            self.output_box.verticalScrollBar().setValue(
                self.output_box.verticalScrollBar().maximum()
            )
        # 2. Typing the code text (Right Block) after the main text is done
        elif self.code_index < len(self.current_code):
            self.code_output_box.insertPlainText(self.current_code[self.code_index])
            self.code_index += 1
            self.code_output_box.verticalScrollBar().setValue(
                self.code_output_box.verticalScrollBar().maximum()
            )
        else:
            self.type_timer.stop()

    # --- Sending Commands ---
    def send_text_command(self):
        command = self.input_box.text().strip()
        if not command:
            return
        self.input_box.clear()
        self.status = "processing"
        self.update()

        self._command_thread = CommandWorker(self.jarvis, command)
        self._command_thread.finished_signal.connect(self.on_command_finished)
        self._command_thread.error_signal.connect(self.on_command_error)
        self._command_thread.start()

    def on_command_finished(self):
        self.status = "idle"
        self.update()

    def on_command_error(self, error_msg: str):
        self.status = "error"
        self.show_jarvis_reply(f"⚠️ Error: {error_msg}")
        self.update()

    # --- Mic ---
    def start_listening_ui(self):
        self.status = "listening"
        self.update()
        try:
            self.jarvis.start_listening()
        except Exception as e:
            self.on_command_error(str(e))

    def stop_listening_ui(self):
        self.status = "idle"
        self.update()
        try:
            self.jarvis.stop_listening()
        except Exception as e:
            self.on_command_error(str(e))

    # --- Animation ---
    def generate_thunder_path(self):
        points = []
        length = 150
        segments = 6
        x, y = 0, 0
        for _ in range(segments):
            x += length / segments
            y += random.randint(-20, 20)
            points.append((x, y))
        return points

    def updateAnimation(self):
        if self.pulse >= 15:
            self.pulse_dir = -1
        elif self.pulse <= 0:
            self.pulse_dir = 1
        self.pulse += self.pulse_dir
        self.angle = (self.angle + 2) % 360
        if self.mask_open > 0:
            self.mask_open -= 20
        elif self.opacity < 1.0:
            self.opacity += 0.05
        if random.random() < 0.05:
            self.thunder_top = self.generate_thunder_path()
        if random.random() < 0.05:
            self.thunder_bottom = self.generate_thunder_path()
        self.update()

    def draw_thunder(self, painter, start_x, start_y, angle_deg, points):
        painter.save()
        painter.translate(start_x, start_y)
        painter.rotate(angle_deg)
        # Use theme-defined color for thunder/lightning
        painter.setPen(QPen(self.theme_colors['thunder_color'], 3))
        last_x, last_y = 0, 0
        for x, y in points:
            painter.drawLine(int(last_x), int(last_y), int(x), int(y))
            last_x, last_y = x, y
        painter.restore()

    # --- Mouse Controls ---
    def reactor_center(self):
        cx = self.width() // 2 + self.center_dx
        cy = self.height() // 2 + self.center_dy
        return cx, cy

    def inside_reactor(self, pos):
        cx, cy = self.reactor_center()
        dx = pos.x() - cx
        dy = pos.y() - cy
        r = 180
        return dx * dx + dy * dy <= r * r

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.inside_reactor(event.pos()):
            self.dragging_rotate = True
            self.last_mouse_pos = event.pos()
            self.setCursor(QCursor(Qt.ClosedHandCursor))
        elif event.button() == Qt.RightButton and self.inside_reactor(event.pos()):
            self.dragging_move = True
            self.last_mouse_pos = event.pos()
            self.setCursor(QCursor(Qt.SizeAllCursor))
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.dragging_rotate:
            dx = event.x() - self.last_mouse_pos.x()
            self.user_angle = (self.user_angle + dx * 0.6) % 360
            self.last_mouse_pos = event.pos()
            self.update()
        elif self.dragging_move:
            dx = event.x() - self.last_mouse_pos.x()
            dy = event.y() - self.last_mouse_pos.y()
            self.center_dx += dx
            self.center_dy += dy
            self.last_mouse_pos = event.pos()
            self.update()
        else:
            if self.inside_reactor(event.pos()):
                self.setCursor(QCursor(Qt.OpenHandCursor))
            else:
                self.setCursor(QCursor(Qt.ArrowCursor))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.dragging_rotate = False
        self.dragging_move = False
        self.setCursor(QCursor(Qt.ArrowCursor))
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        delta_steps = event.angleDelta().y() / 120.0
        self.user_angle = (self.user_angle + delta_steps * 10.0) % 360
        self.update()
        super().wheelEvent(event)

    # --- Painting ---
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        if self.mask_open > 0:
            painter.setBrush(QColor(0, 0, 0))
            painter.setPen(Qt.NoPen)
            painter.drawRect(0, 0, self.width() // 2 + self.mask_open, self.height())
            painter.drawRect(self.width() // 2 - self.mask_open, 0, self.width(), self.height())

        painter.setOpacity(self.opacity)
        
        # Get theme colors dynamically
        primary_color_220 = self.theme_colors['primary_qcolor_220']
        accent_color_180 = self.theme_colors['accent_qcolor_180']
        ring_color_200 = self.theme_colors['ring_qcolor_200']
        grad_color_120 = self.theme_colors['grad_color_120']
        primary_qcolor = QColor(self.theme_colors['primary_hex'])


        # Outer Window Border
        painter.setPen(QPen(ring_color_200, 14))
        painter.drawRoundedRect(8, 8, self.width() - 16, self.height() - 16, 20, 20)
        painter.setPen(QPen(accent_color_180, 4))
        painter.drawRoundedRect(20, 20, self.width() - 40, self.height() - 40, 18, 18)

        cx, cy = self.reactor_center()

        # Reactor Pulse Glow
        grad = QRadialGradient(cx, cy, 280 + self.pulse)
        grad.setColorAt(0, grad_color_120)
        grad.setColorAt(1, QColor(0, 255, 255, 0))
        painter.setBrush(grad)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(cx - 280 - self.pulse, cy - 280 - self.pulse, 560 + self.pulse * 2, 560 + self.pulse * 2)

        # Status Ring Logic
        if self.status == "idle":
            status_ring_color = ring_color_200
        elif self.status == "listening":
            status_ring_color = QColor(0, 255, 0, 230)
        elif self.status == "processing":
            status_ring_color = QColor(255, 215, 0, 230)
        else: # error
            status_ring_color = QColor(255, 0, 0, 230)

        # Outer Status Ring
        painter.setPen(QPen(status_ring_color, 10))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(cx - 190, cy - 190, 380, 380)

        # Inner Static Ring
        painter.setPen(QPen(primary_color_220, 8))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(cx - 160, cy - 160, 320, 320)

        # Rotating Vanes
        painter.translate(cx, cy)
        painter.rotate((self.angle + self.user_angle) % 360)
        for _ in range(10):
            painter.setPen(QPen(primary_color_220, 6))
            painter.drawLine(0, 0, 0, -120)
            painter.rotate(36)
        painter.resetTransform()

        # Center Light Core
        painter.setBrush(primary_qcolor)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(cx - 60, cy - 60, 120, 120)

        # Center Bright Spot
        grad2 = QRadialGradient(cx, cy, 80)
        grad2.setColorAt(0, QColor(255, 255, 255, 230))
        grad2.setColorAt(1, primary_qcolor.lighter(150))
        painter.setBrush(grad2)
        painter.drawEllipse(cx - 80, cy - 80, 160, 160)

        # Energy Bolts (Thunder)
        self.draw_thunder(painter, cx, cy - 160, -80, self.thunder_top)
        self.draw_thunder(painter, cx, cy + 160, 40, self.thunder_bottom)

        # Display Title
        painter.setFont(QFont("Arial", 36, QFont.Bold))
        painter.setPen(QPen(primary_color_220))
        painter.drawText(80, 120, "J .A. R. V. I. S")

        painter.setFont(QFont("Arial", 14, QFont.Normal))
        painter.setPen(QPen(accent_color_180))
        painter.drawText(82, 150, f"Theme: {self.theme_colors['name']}")

if __name__ == '__main__':
    # Initialize the core and UI
    app = QApplication(sys.argv)
    jarvis_core = JarvisCore()
    ui = JarvisUI(jarvis_core)
    ui.show()
    sys.exit(app.exec_())
