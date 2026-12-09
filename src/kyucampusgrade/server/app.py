"""
Starts the KYUCampusGrade grading server.

The server registers the GradingService with the Pyro5
Name Server so lecturer and student clients can locate it.
"""

import Pyro5.api

from kyucampusgrade.concurrency.synchronization import (
    configure_pyro_concurrency,
)
from kyucampusgrade.notifications.callbacks import NotificationDispatcher
from kyucampusgrade.server.grading_service import GradingService


SERVICE_NAME = "kyucampusgrade.grading"


def main():
    # Serve many lecturers and students at the same time
    configure_pyro_concurrency()

    dispatcher = NotificationDispatcher()
    service = GradingService(dispatcher=dispatcher)

    # Create a Pyro daemon to expose the service
    daemon = Pyro5.api.Daemon()

    # Register the grading service with the daemon
    uri = daemon.register(service)

    # Locate the Pyro Name Server
    name_server = Pyro5.api.locate_ns()

    # Make the service discoverable to clients
    name_server.register(SERVICE_NAME, uri)

    print("KYUCampusGrade server is running.")
    print(f"Service name: {SERVICE_NAME}")
    print("Waiting for client requests...")

    try:
        daemon.requestLoop()
    except KeyboardInterrupt:
        print("\nShutting down grading server.")
    finally:
        name_server.remove(SERVICE_NAME)
        daemon.close()
        dispatcher.shutdown()


if __name__ == "__main__":
    main()
    
