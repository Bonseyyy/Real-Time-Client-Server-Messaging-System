"""
network_utils.py: helps phones find the laptop on the local Wi-Fi (Member 1).
"""
import socket


def get_lan_ip() -> str:
    """Return the laptop's LAN IP (the address phones must use).

    Connecting a UDP socket sends no packets; it just makes the OS pick the
    outgoing interface, whose address we then read back.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def print_access_info(port: int) -> None:
    """Print the URLs and (if the `qrcode` package is installed) a scannable QR."""
    ip = get_lan_ip()
    url = f"http://{ip}:{port}"
    print("=" * 60)
    print(f" Chat client  : {url}/")
    print(f" Stats page   : {url}/stats/ui")
    print(f" WebSocket    : ws://{ip}:{port}/ws?user=<name>&token=<token>")
    print(" Phones must be on the SAME Wi-Fi as this laptop.")
    print("=" * 60)
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(url + "/")
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except (ImportError, UnicodeError):
        print(" (pip install qrcode to show a QR code here)")
