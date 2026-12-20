"""How long the user has been idle, via GNOME's DBus services."""
from datetime import timedelta
from typing import Optional

# Inhibit flag for "idle" in org.gnome.SessionManager (video calls, players)
INHIBIT_IDLE = 8


class IdleMonitor:
    """Reads the time since the last keyboard/mouse input.

    Returns None if the services are unavailable (not GNOME), in which case
    idle detection is simply off. While an application inhibits idling (a
    video call or a playing video), the user counts as not idle.
    """

    def __init__(self, bus):
        self._mutter = None
        self._session = None
        try:
            self._mutter = bus.get('org.gnome.Mutter.IdleMonitor',
                                   '/org/gnome/Mutter/IdleMonitor/Core')
        except Exception as e:
            print(f"Warning: idle detection unavailable: {e}")
        try:
            self._session = bus.get('org.gnome.SessionManager', '/org/gnome/SessionManager')
        except Exception:
            pass

    @property
    def available(self) -> bool:
        return self._mutter is not None

    def idle_time(self) -> Optional[timedelta]:
        """Time since the last input, or None if unknown."""
        if self._mutter is None:
            return None
        try:
            if self._session is not None and self._session.IsInhibited(INHIBIT_IDLE):
                return timedelta(0)
            return timedelta(milliseconds=self._mutter.GetIdletime())
        except Exception:
            return None
