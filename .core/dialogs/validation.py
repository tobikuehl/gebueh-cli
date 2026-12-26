import re

from docx.shared import RGBColor


def nicht_leer(text: str):
    return True if len(text.strip()) > 0 else "Dieses Feld darf nicht leer sein."


def iban_validieren(text: str):
    """Prüft Format und ISO-13616-Prüfsumme (Mod 97) einer IBAN."""
    iban = text.replace(" ", "").strip().upper()
    if not iban:
        return "Bitte eine IBAN eingeben."
    if not re.match(r"^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$", iban):
        return "Ungültiges IBAN-Format (z. B. DE89 3704 0044 0532 0130 00)."

    # Erste 4 Zeichen ans Ende schieben & Buchstaben in Zahlen (A=10 .. Z=35) wandeln
    umgestellt = iban[4:] + iban[:4]
    ziffern_str = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in umgestellt)
    if int(ziffern_str) % 97 != 1:
        return "IBAN-Prüfsumme ist ungültig (Zahlendreher?)."
    return True


def bic_validieren(text: str):
    """Prüft das ISO-9362-Format einer BIC (8 oder 11 Zeichen, optional leer)."""
    bic = text.replace(" ", "").strip().upper()
    if not bic:
        return True
    if not re.match(r"^[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$", bic):
        return "Ungültige BIC (muss 8 oder 11 Zeichen lang sein, z. B. COBADEFFXXX)."
    return True


ERLAUBTE_LOGO_ENDUNGEN = {".png", ".jpg", ".jpeg", ".gif", ".bmp"}


def logo_pfad_validieren(text: str):
    """Prüft, ob der Logo-Pfad leer ist oder auf eine unterstützte Bilddatei verweist."""
    from . import BASE_DIR

    pfad_str = text.strip()
    if not pfad_str:
        return True
    logo_full = (BASE_DIR / pfad_str).resolve()
    if not logo_full.is_relative_to(BASE_DIR.resolve()):
        return f"Logo-Pfad muss innerhalb des Projektordners liegen: {pfad_str}"
    if not logo_full.exists() or not logo_full.is_file():
        return f"Datei nicht gefunden: {pfad_str}"
    if logo_full.suffix.lower() not in ERLAUBTE_LOGO_ENDUNGEN:
        erlaubt = ", ".join(sorted(ERLAUBTE_LOGO_ENDUNGEN))
        return (
            f"Nicht unterstütztes Bildformat ({logo_full.suffix}). "
            f"Erlaubt für PDF & DOCX: {erlaubt}"
        )
    return True


def hex_to_rgb(hex_str: str, default=(26, 79, 124)) -> RGBColor:
    """Konvertiert einen Hex-Farbcode (z.B. '#1a4f7c') in ein RGBColor-Objekt."""
    from . import RGBColor as _RGBColor

    if not hex_str:
        return _RGBColor(*default)
    hex_str = hex_str.lstrip("#").strip()
    if len(hex_str) == 6:
        try:
            r, g, b = bytes.fromhex(hex_str)
            return _RGBColor(r, g, b)
        except ValueError:
            pass
    return _RGBColor(*default)
