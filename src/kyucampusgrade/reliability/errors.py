"""Helpers for reporting communication failures to command-line clients."""

import Pyro5.errors


def communication_error_message(error):
    """Return a safe, actionable message for a Pyro communication error."""
    if isinstance(error, Pyro5.errors.CommunicationError):
        return "Could not reach the grading server. Check the connection and try again."
    return "The grading service request failed. Check the server and try again."
