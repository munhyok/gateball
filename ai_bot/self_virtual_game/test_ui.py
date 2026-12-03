"""Optional actual Qt widget smoke test, no VTK, camera or ROS."""
from PyQt5.QtCore import Qt,QEvent,QPointF
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication,QWidget,QStackedWidget,QFrame,QLabel
from sim_journal import Journal
from sim_hud import SimulationHUD
from sim_engine import DEFAULT_BALL,DEFAULT_GATES,DEFAULT_POLE,plan_shot

app=QApplication([])
class Owner(QWidget):
    def __init__(self):
        super().__init__(); self.resize(1280,720); self._held_actions=set()
        self.stack=QStackedWidget(self); self.stack.setGeometry(0,0,1280,720)
        self.play_page=QWidget(); self.stack.addWidget(self.play_page)
        self.play_viewer_wrap=QFrame(self.play_page); self.play_viewer_wrap.setGeometry(0,0,1280,720)
        self.lbl_play_coord=QLabel('coordinates',self.play_viewer_wrap); self.lbl_play_coord.setGeometry(12,10,100,26)
        self.play_top_right_bar=QFrame(self.play_viewer_wrap); self.play_top_right_bar.setGeometry(800,10,460,30)
        self.minimap_frame=QFrame(self.play_viewer_wrap); self.minimap_frame.setGeometry(1040,490,226,216)
        self.loading_overlay=QFrame(self.play_viewer_wrap); self.loading_overlay.hide()
o=Owner(); j=Journal(); hud=SimulationHUD(o,j); o.show(); hud.reposition(); app.processEvents()
assert hud.chat.isVisible() and not hud.debug.isVisible()
j.planned(1,DEFAULT_BALL,DEFAULT_GATES,DEFAULT_POLE,plan_shot(DEFAULT_BALL,DEFAULT_GATES,1,DEFAULT_POLE)); hud.refresh()
hud.set_debug(True); app.processEvents(); assert hud.debug.isVisible() and '[PLAN]' in hud.debug.log.toPlainText()
assert hud.debug.geometry().right()<hud.chat.geometry().left()
hud.input.setText('각도?'); hud.ask(); assert '나 | 각도?' in hud.chat.log.toPlainText() and hud.owns(hud.input)
hud.set_debug(False); assert not hud.debug.isVisible(); hud.set_debug(True); assert '[PLAN]' in hud.debug.log.toPlainText()
# Exercise the actual drag event handlers, independent of a physical mouse.
handle=hud.debug_handle
before=(hud.debug.width(),hud.debug.height()); g=handle.mapToGlobal(handle.rect().center()); local=QPointF(handle.rect().center())
for kind,delta,button,buttons in ((QEvent.MouseButtonPress,(0,0),Qt.LeftButton,Qt.LeftButton),(QEvent.MouseMove,(100,60),Qt.NoButton,Qt.LeftButton),(QEvent.MouseButtonRelease,(100,60),Qt.LeftButton,Qt.NoButton)):
    event=QMouseEvent(kind,local,QPointF(g.x()+delta[0],g.y()+delta[1]),button,buttons,Qt.NoModifier)
    QApplication.sendEvent(handle,event)
app.processEvents(); resized=(hud.debug.width(),hud.debug.height())
assert resized==(before[0]+100,before[1]+60), (before,resized)
QTest.mouseClick(hud.debug_toggle,Qt.LeftButton); app.processEvents()
assert hud.debug_minimized and hud.debug.isVisible() and hud.debug.height()==42
assert not hud.debug.log.isVisible() and not handle.isVisible()
j.transition('BALL_ROLLING',1,1); hud.refresh()
hud.set_debug(False); hud.set_debug(True); assert hud.debug.height()==42
QTest.mouseClick(hud.debug_toggle,Qt.LeftButton); app.processEvents()
assert not hud.debug_minimized and handle.isVisible() and hud.debug.log.isVisible()
assert (hud.debug.width(),hud.debug.height())==resized and 'BALL_ROLLING' in hud.debug.log.toPlainText()
hud.resize_debug(10000,10000); assert hud.debug.geometry().right()+48<hud.chat.geometry().left()
hud.resize_debug(1,1); assert (hud.debug.width(),hud.debug.height())==(220,132)
j.reset(); hud.refresh(); assert '[PLAN]' not in hud.debug.log.toPlainText()
o.close(); print('Qt HUD smoke test OK')
