
"""
Student client.

Allows students to retrieve their published marks
from the remote grading service.
"""

import Pyro5.api


SERVICE_NAME = "kyucampusgrade.grading"


def connect_to_server():
    name_server = Pyro5.api.locate_ns()
    service_uri = name_server.lookup(SERVICE_NAME)
    return Pyro5.api.Proxy(service_uri)


def main():
    service = connect_to_server()

    try:
        print("=== KYUCampusGrade Student Portal ===")

        student_id = input("Student ID: ").strip()
        unit_code = input("Unit code: ").strip()

        mark = service.getMark(student_id, unit_code)

        print(f"\nYour mark for {unit_code}: {mark}")

    except (ValueError, Pyro5.errors.PyroError) as error:
        print(f"Unable to retrieve mark: {error}")
    finally:
        service._pyroRelease()


if __name__ == "__main__":
    main()
