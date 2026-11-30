import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from receiver import ReceiverHTTPServer

class HTTPDisconnectTest(unittest.TestCase):
    def test_expected_disconnects(self):
        with ReceiverHTTPServer(('127.0.0.1', 0), None) as server:
            with patch.object(ThreadingHTTPServer, 'handle_error') as fallback:
                for error in (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    try:
                        raise error('peer disconnected')
                    except error:
                        server.handle_error(None, ('127.0.0.1', 1234))
                fallback.assert_not_called()
    def test_unexpected_errors_remain_visible(self):
        with ReceiverHTTPServer(('127.0.0.1', 0), None) as server:
            with patch.object(ThreadingHTTPServer, 'handle_error') as fallback:
                try:
                    raise RuntimeError('unexpected failure')
                except RuntimeError:
                    server.handle_error(None, ('127.0.0.1', 1234))
                fallback.assert_called_once_with(None, ('127.0.0.1', 1234))
