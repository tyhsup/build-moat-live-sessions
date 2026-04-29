import io
import qrcode
from PIL import Image

def generate_qr_with_logo(target_url: str, logo_bytes: bytes) -> bytes:
    """
    產生帶有 Logo 的 QR Code 並回傳 PNG 格式的 bytes。
    """
    # 1. 建立 QR Code 物件，設定 ERROR_CORRECT_H (30% 容錯率)
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4,
    )
    qr.add_data(target_url)
    qr.make(fit=True)

    # 2. 將 QR Code 轉為 RGB 模式的 PIL Image
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qr_width, qr_height = qr_img.size

    # 3. 讀取 Logo 並處理尺寸
    logo = Image.open(io.BytesIO(logo_bytes))
    
    # 計算 Logo 最大邊長 (不超過 QR Code 的 25%)
    max_logo_size = int(qr_width * 0.25)
    
    # 縮放 Logo (保持比例)
    logo.thumbnail((max_logo_size, max_logo_size), Image.Resampling.LANCZOS)
    
    # 4. 計算 Logo 置中位置
    logo_width, logo_height = logo.size
    paste_x = (qr_width - logo_width) // 2
    paste_y = (qr_height - logo_height) // 2

    # 5. 將 Logo 貼到 QR Code 正中央
    # 如果 Logo 有 Alpha 通道 (RGBA)，使用其作為 mask 以處理透明度
    if logo.mode == 'RGBA':
        qr_img.paste(logo, (paste_x, paste_y), mask=logo)
    else:
        qr_img.paste(logo, (paste_x, paste_y))

    # 6. 將合成後的圖片轉為 PNG 格式的 byte array
    img_byte_arr = io.BytesIO()
    qr_img.save(img_byte_arr, format='PNG')
    return img_byte_arr.getvalue()
