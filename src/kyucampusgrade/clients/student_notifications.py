"""
Student notification listener.

Lets a student subscribe to a unit and be told the moment the lecturer
publishes the results. The client starts a small Pyro5 daemon so the
server can call it back, then waits for the notification.

Run on the student's machine:

    python -m kyucampusgrade.clients.student_notifications
    python -m kyucampusgrade.clients.student_notifications --host 192.168.1.20

``--host`` must be an address the server machine can reach. The default
(localhost) only works when server and student run on the same computer.
"""

import argparse
import threading

import Pyro5.api
import Pyro5.errors


SERVICE_NAME = "kyucampusgrade.grading"


@Pyro5.api.expose
class NotificationReceiver:
    """The object the server calls when results are published."""

    def __init__(self, on_notification=None):
        self._on_notification = on_notification or self._print
        self.received = []
        self.arrived = threading.Event()

    def notify(self, payload):
        self.received.append(payload)
        self._on_notification(payload)
        self.arrived.set()

    @staticmethod
    def _print(payload):
        print(f"\n[Notification] {payload['message']}")


def start_receiver(receiver, host="localhost"):
    """
    Expose the receiver through a Pyro5 daemon running in the background.

    Returns (daemon, callback_uri).
    """
    daemon = Pyro5.api.Daemon(host=host)
    callback_uri = daemon.register(receiver)

    threading.Thread(
        target=daemon.requestLoop,
        name="student-callback-daemon",
        daemon=True,
    ).start()

    return daemon, str(callback_uri)


def connect_to_server():
    name_server = Pyro5.api.locate_ns()
    service_uri = name_server.lookup(SERVICE_NAME)
    return Pyro5.api.Proxy(service_uri)


def main():
    parser = argparse.ArgumentParser(description="KYUCampusGrade notifications")
    parser.add_argument(
        "--host",
        default="localhost",
        help="address the server can use to reach this client",
    )
    args = parser.parse_args()

    service = connect_to_server()
    receiver = NotificationReceiver()
    daemon, callback_uri = start_receiver(receiver, host=args.host)
    student_id = unit_code = None

    try:
        print("=== KYUCampusGrade Student Notifications ===")

        student_id = input("Student ID: ").strip()
        unit_code = input("Unit code: ").strip()

        # Collect anything missed while this client was offline
        for missed in service.getPendingNotifications(student_id):
            print(f"[Missed while offline] {missed['message']}")

        result = service.subscribe(student_id, unit_code, callback_uri)
        print(result["message"])

        if result["already_published"]:
            print("Use the student portal to view your mark.")
            return

        print("Waiting for results to be published (Ctrl+C to stop)...")
        receiver.arrived.wait()
        print("Use the student portal to view your mark.")

    except KeyboardInterrupt:
        if student_id and unit_code:
            service.unsubscribe(student_id, unit_code)
        print("\nSubscription cancelled.")
    except (ValueError, Pyro5.errors.PyroError) as error:
        print(f"Request failed: {error}")
    finally:
        daemon.shutdown()
        service._pyroRelease()


if __name__ == "__main__":
    main()