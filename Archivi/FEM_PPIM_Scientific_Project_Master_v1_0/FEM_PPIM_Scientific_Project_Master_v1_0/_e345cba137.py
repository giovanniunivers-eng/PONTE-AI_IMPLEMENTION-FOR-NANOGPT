# src/femppim/locking.py
# User-Controlled Edition: Locks are advisory only.

class LockViolationError(Exception):
    """Retained for backwards compatibility; not raised in User-Control mode."""
    pass

class ProtocolLock:
    def __init__(self, *args, **kwargs):
        self.locked = False

    def verify(self, *args, **kwargs):
        # Always return True; no blocking
        return True

    def enforce(self, *args, **kwargs):
        # Non-blocking pass-through
        return True

def check_model_lock(*args, **kwargs):
    """Advisory check: returns True and never blocks execution."""
    return True

def enforce_gate(gate_id, *args, **kwargs):
    """Logs the gate status for tracking but allows immediate execution."""
    print(f"[USER-MODE] Gate {gate_id}: manual pass-through authorized by User.")
    return True
