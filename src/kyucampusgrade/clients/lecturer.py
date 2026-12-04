
"""
Lecturer client.

Allows lecturers to submit marks and publish unit results
through the remote grading service.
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
        print("=== KYUCampusGrade Lecturer Portal ===")

        student_id = input("Student ID: ").strip()
        unit_code = input("Unit code: ").strip()
        mark = float(input("Student mark (0-100): "))

        result = service.submitMark(student_id, unit_code, mark)
        print(result["message"])

        publish = input("Publish results for this unit? (y/n): ").strip().lower()

        if publish == "y":
            result = service.publishMarks(unit_code)
            print(result["message"])
            print(f"Marks published: {result['published_count']}")

    except (ValueError, Pyro5.errors.PyroError) as error:
        print(f"Request failed: {error}")
    finally:
        service._pyroRelease()


if __name__ == "__main__":
    main()
