
"""
Starts the KYUCampusGrade grading server.

The server registers the GradingService with the Pyro5
Name Server so lecturer and student clients can locate it.
"""

import Pyro5.api

from kyucampusgrade.server.grading_service import GradingService


SERVICE_NAME = "kyucampusgrade.grading"


def main():
    service = GradingService()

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


if __name__ == "__main__":
    main()
