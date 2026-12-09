"""Enable the v2 Hops animation timer only while Play is on.

Paste into a local GhPython component. Inputs: play (bool), timer_id (text).
The timer should target Fire Escape Hops and be locked initially.
"""
import System

status = 'Animation paused'
doc = ghenv.Component.OnPingDocument()
try:
    timer = doc.FindObject(System.Guid(str(timer_id)), False) if doc and timer_id else None
    if timer is None:
        status = 'Animation timer not found'
    else:
        timer.Locked = not bool(play)
        status = 'Animation playing' if play else 'Animation paused'
except Exception as error:
    status = 'Animation timer: {}'.format(error)
