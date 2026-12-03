"""Translucent simulator-only panels; no Agent/ROS/physical device dependencies."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame,QLabel,QPlainTextEdit,QLineEdit,QPushButton,QVBoxLayout,QHBoxLayout,QLayout,QSizePolicy
from sim_journal import panel_geometry,PHASES

class Panel(QFrame):
    def __init__(self,parent,name,title):
        super().__init__(parent); self.setObjectName(name)
        self.setStyleSheet(f'''QFrame#{name} {{background-color:rgba(12,22,35,205);border:1px solid #71859b;border-radius:9px;}}
        QLabel {{color:#e8f1ff;background:transparent;border:none;}}
        QPlainTextEdit {{color:#edf5ff;background-color:rgba(8,16,28,90);border:none;font-size:12px;}}
        QLineEdit {{color:#fff;background:#18283a;border:1px solid #71859b;border-radius:4px;padding:4px;}}
        QPushButton {{color:#fff;background:#28597b;border:1px solid #71859b;border-radius:4px;padding:4px;}}''')
        self.layout_=QVBoxLayout(self); self.layout_.setContentsMargins(8,6,8,6); self.layout_.setSpacing(4)
        self.layout_.setSizeConstraint(QLayout.SetNoConstraint)
        self.header=QHBoxLayout(); self.header.addWidget(QLabel(title,self),1); self.layout_.addLayout(self.header)
        self.log=QPlainTextEdit(self); self.log.setReadOnly(True); self.log.document().setMaximumBlockCount(1600)
        self.layout_.addWidget(self.log,1); self._last_text=None
        self.hide()
    def update_log(self,lines):
        text='\n\n'.join(lines)
        if text==self._last_text:return
        bar=self.log.verticalScrollBar(); old=bar.value(); at_end=old>=bar.maximum()-2
        self.log.setPlainText(text); self._last_text=text
        bar.setValue(bar.maximum() if at_end else min(old,bar.maximum()))

class DebugResizeHandle(QLabel):
    """Resize the child panel, not the containing main window (QSizeGrip)."""
    def __init__(self,hud):
        super().__init__('◢',hud.debug)
        self.hud=hud; self._origin=None; self._size=None
        self.setFixedSize(20,18); self.setAlignment(Qt.AlignCenter)
        self.setCursor(Qt.SizeFDiagCursor); self.setToolTip('드래그하여 디버깅창 크기 조절')
        self.setStyleSheet('color:#b9d8f4;background:transparent;border:none;')
    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton and not self.hud.debug_minimized:
            self._origin=event.globalPos(); self._size=(self.hud.debug.width(),self.hud.debug.height())
            self.hud.owner._held_actions.clear(); event.accept(); return
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self._origin is not None and event.buttons() & Qt.LeftButton:
            d=event.globalPos()-self._origin
            self.hud.resize_debug(self._size[0]+d.x(),self._size[1]+d.y())
            event.accept(); return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton and self._origin is not None:
            self._origin=None; self._size=None; event.accept(); return
        super().mouseReleaseEvent(event)
    def hideEvent(self,event):
        self._origin=None; self._size=None
        super().hideEvent(event)

class SimulationHUD:
    def __init__(self,owner,journal):
        self.owner=owner; self.journal=journal; self.debug_enabled=False
        self.debug_minimized=False; self.debug_size=None
        parent=owner.play_viewer_wrap
        self.chat=Panel(parent,'virtualChat','ROKEY | AI 대화 (PC)')
        self.debug=Panel(parent,'virtualDebug','DEBUG | 시뮬레이션')
        self.status=QLabel('대기 중',self.chat); self.chat.layout_.addWidget(self.status)
        row=QHBoxLayout(); self.input=QLineEdit(self.chat); self.input.setPlaceholderText('왜 이렇게 쳤어?'); self.input.setMaxLength(500)
        send=QPushButton('전송',self.chat); row.addWidget(self.input,1); row.addWidget(send); self.chat.layout_.addLayout(row)
        send.clicked.connect(self.ask); self.input.returnPressed.connect(self.ask)
        self.debug_toggle=QPushButton('−',self.debug); self.debug_toggle.setFixedWidth(28)
        self.debug_toggle.setToolTip('디버깅창 최소화')
        self.debug.header.addWidget(self.debug_toggle); self.debug_toggle.clicked.connect(self.toggle_debug_minimized)
        close=QPushButton('닫기',self.debug); self.debug.header.addWidget(close); close.clicked.connect(lambda:self.set_debug(False))
        # A separate footer makes the drag target independent of the scrollbars.
        footer=QHBoxLayout(); footer.setContentsMargins(0,0,0,0); footer.addStretch(1)
        self.debug_handle=DebugResizeHandle(self); footer.addWidget(self.debug_handle)
        self.debug.layout_.addLayout(footer)
        self.debug.log.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.refresh()
    def ask(self):
        text=self.input.text().strip()
        if not text:return
        self.owner._held_actions.clear(); self.input.clear(); self.journal.answer(text); self.refresh()
    def set_debug(self,enabled):
        self.debug_enabled=bool(enabled); self.reposition()
    def toggle_debug_minimized(self):
        self.owner._held_actions.clear()
        self.debug_minimized=not self.debug_minimized
        self.debug.log.setVisible(not self.debug_minimized)
        self.debug_handle.setVisible(not self.debug_minimized)
        self.debug_toggle.setText('+' if self.debug_minimized else '−')
        self.debug_toggle.setToolTip('디버깅창 복원' if self.debug_minimized else '디버깅창 최소화')
        self.reposition()
    def resize_debug(self,w,h):
        if self.debug_minimized: return
        # Clamp requested size to the current available geometry. The preference
        # is retained across hide/show, minimization and resolution changes.
        self.debug_size=(max(220,int(w)),max(132,int(h)))
        self.reposition()
        if self.debug.isVisible():
            self.debug_size=(self.debug.width(),self.debug.height())
    def refresh(self):
        self.chat.update_log(self.journal.chat); self.debug.update_log(self.journal.debug)
        self.status.setText(f'AI 차례 · {getattr(self.owner, "turn_number", 1)}턴 · {PHASES.get(self.journal.phase,self.journal.phase)} · {self.journal.score}/5점 · {self.journal.strokes}타')
    def reposition(self):
        o=self.owner
        if o.stack.currentWidget() is not o.play_page:
            self.chat.hide(); self.debug.hide(); return
        p=o.play_viewer_wrap
        chat,debug=panel_geometry(p.width(),p.height(),o.lbl_play_coord.geometry().bottom(),o.play_top_right_bar.geometry().bottom(),o.minimap_frame.y(),o.minimap_frame.geometry().right()+1,
                                  self.debug_size,self.debug_minimized)
        for panel,geom,enabled in ((self.chat,chat,True),(self.debug,debug,self.debug_enabled)):
            if geom and enabled: panel.setGeometry(*geom); panel.show(); panel.raise_()
            else: panel.hide()
        if o.loading_overlay.isVisible(): o.loading_overlay.raise_()
    def owns(self,widget):
        return any(widget is p or (hasattr(widget,'parentWidget') and p.isAncestorOf(widget)) for p in (self.chat,self.debug))

# unexpected local edit
