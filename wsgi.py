"""Production entry point. Import in the single Gunicorn worker, without preload."""
from app import app, clock_loop, socketio

# Gunicorn imports app.py rather than running its __main__ block, so start the
# round timer and empty-room cleanup here as well.
socketio.start_background_task(clock_loop)
