from utils.autolocal import AutoLocalConnection


def get_deploy_dir() -> str:
    """Determine where the firesim/deploy directory is and return its path.

    Returns:
        Path to firesim/deploy directory.
    """
    res = AutoLocalConnection.local_standalone("pwd")
    deploydir = res.stdout.strip()
    return deploydir
