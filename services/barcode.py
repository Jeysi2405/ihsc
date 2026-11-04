import io
import base64
import qrcode

def generate_qr_base64(data: str) -> str:
    """Generates a crisp monochrome QR code as an inline base64 Data URL.
    Contains solely the provided identifier string (e.g. Patient Number or Encounter ID).
    """
    if not data:
        return ""

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=4,
        border=1,
    )
    qr.add_data(str(data).strip())
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"

