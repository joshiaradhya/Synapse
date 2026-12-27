import signal
import threading
import logging
import sys

from backend.app.observability import configure_logging, log_event
from backend.app.worker.runtime import run_worker


def main() -> None:
    configure_logging()
    stop = threading.Event()

    def request_stop(_signum, _frame) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    try:
        run_worker(stop)
    except Exception as exc:
        log_event(
            logging.getLogger("synapse.worker"),
            logging.ERROR,
            "worker_process_failed",
            service="synapse-worker",
            error_category=type(exc).__name__,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
