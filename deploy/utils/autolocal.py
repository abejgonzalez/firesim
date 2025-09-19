from fabric import Connection  # type: ignore


class AutoLocalConnection(Connection):
    """
    A Connection subclass that automatically uses local()
    instead of run() when the target host is 'localhost'.
    """

    def run(self, command, **kwargs):
        if self.host in ["localhost", "127.0.0.1", "::1"]:
            # Use self.local() to maintain the context.
            return self.local(command, **kwargs)

        # For any other host, use the default SSH behavior.
        return super().run(command, **kwargs)

    @staticmethod
    def local_create_conn(command, **kwargs):
        """
        Run a command locally. Create a connection object
        to use downstream if wanted.
        """
        conn = AutoLocalConnection("localhost")
        return conn, conn.run(command, **kwargs)

    @staticmethod
    def local_standalone(command, **kwargs):
        """
        Run a command locally.
        """
        _, res = AutoLocalConnection.local_create_conn(command, **kwargs)
        return res
