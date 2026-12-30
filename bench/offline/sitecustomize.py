"""Loaded by every Python in the judge's sandbox. A refused connection looks like a computer that is offline, which test suites know how to handle."""
import errno, socket

connect = socket.socket.connect


def offline(self, address):
    try:
        return connect(self, address)
    except PermissionError:
        raise OSError(errno.ENETUNREACH, "Network is unreachable") from None


socket.socket.connect = offline
