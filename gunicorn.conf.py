"""Single game process with threads for Socket.IO's long-lived connections."""
import os

bind = f"{os.environ.get('HOST', '127.0.0.1')}:{int(os.environ.get('PORT', '5050'))}"
workers = 1  # Rooms and tokens live in memory; never increase this.
worker_class = "gthread"
threads = 100
preload_app = False  # The clock must start in the worker, not the master.
accesslog = "-"
errorlog = "-"
