"""Label and button that translate their text (English -> Khmer) and, on Linux, draw Khmer as a picture."""
import customtkinter as ctk

from core import i18n, khmer

PX_PER_PT = 96 / 72           # Tk points -> pixels at the usual 96 dpi


def _font_info(font):
    """(size in points, bold) from a tuple or a CTkFont."""
    size, bold = 13, False
    if isinstance(font, ctk.CTkFont):
        size, bold = font.cget("size"), font.cget("weight") == "bold"
    elif isinstance(font, (tuple, list)):
        if len(font) > 1:
            size = font[1]
        bold = "bold" in [str(x) for x in font[2:]]
    return abs(int(size)), bold


def _color(value, fallback):
    if isinstance(value, (tuple, list)):
        value = value[1 if ctk.get_appearance_mode() == "Dark" else 0]
    if value in (None, "transparent"):
        value = fallback
    return value


class _KMixin:
    """Mixed into CTkLabel / CTkButton. `text` is the English key; it is translated when shown."""
    _default_color = "#e8ecff"

    def _k_setup(self, kw, default_font=None):
        self._ktext = kw.get("text", "")
        self._kfont = kw.get("font") or default_font
        self._kcolor = kw.get("text_color")
        self._kwrap = kw.get("wraplength", 0)
        self._kjustify = kw.get("justify", "left")
        self._kimage = None
        return kw

    def _k_show(self, kw):
        """Replace kw['text'] by the translated text, or by an image when Tk cannot draw it."""
        shown = i18n.tr(self._ktext)
        kw.pop("image", None)
        if khmer.needs_image(shown) and khmer.available():
            size, bold = _font_info(self._kfont)
            color = _color(self._kcolor, self._default_color)
            wrap = int(self._kwrap or 0)
            center = self._kjustify == "center"
            pil = khmer.render(shown, int(size * PX_PER_PT), color, bold, wrap, center)
            self._kimage = ctk.CTkImage(light_image=pil, dark_image=pil, size=pil.size)
            kw["text"] = ""
            kw["image"] = self._kimage
        else:
            self._kimage = None
            kw["text"] = shown
            kw["image"] = None
        return kw


class KLabel(_KMixin, ctk.CTkLabel):
    def __init__(self, master, text="", **kw):
        kw["text"] = text
        self._k_setup(kw)
        image_given = kw.get("image")
        kw = self._k_show(kw)
        if image_given is not None:                       # a caller-supplied image wins
            kw["image"] = image_given
        if kw.get("image") is None:
            kw.pop("image")
        super().__init__(master, **kw)

    def configure(self, require_redraw=False, **kw):
        if "font" in kw:
            self._kfont = kw["font"]
        if "text_color" in kw:
            self._kcolor = kw["text_color"]
        if "wraplength" in kw:
            self._kwrap = kw["wraplength"]
        if "text" in kw:
            self._ktext = kw["text"]
        if {"text", "font", "text_color"} & set(kw):
            shown = self._k_show({})
            kw["text"] = shown["text"]
            if "image" not in kw:                 # a picture passed in the same call wins
                kw["image"] = shown["image"]
        if "image" in kw and kw["image"] is None:
            self.clear_image()
            kw.pop("image")
        super().configure(require_redraw=require_redraw, **kw)

    def clear_image(self):
        """CTkLabel keeps showing the old picture when image=None; remove it ourselves."""
        self._image = None
        try:
            self._label.configure(image="")
            self._label.image = None
        except Exception:
            pass


class KButton(_KMixin, ctk.CTkButton):
    def __init__(self, master, text="", **kw):
        kw["text"] = text
        self._k_setup(kw)
        self._default_color = "#ffffff"
        kw = self._k_show(kw)
        if kw.get("image") is None:
            kw.pop("image")
        super().__init__(master, **kw)

    def configure(self, require_redraw=False, **kw):
        if "font" in kw:
            self._kfont = kw["font"]
        if "text_color" in kw:
            self._kcolor = kw["text_color"]
        if "wraplength" in kw:
            self._kwrap = kw["wraplength"]
        if "text" in kw:
            self._ktext = kw["text"]
        if {"text", "font", "text_color"} & set(kw):
            shown = self._k_show({})
            kw["text"] = shown["text"]
            if "image" not in kw:                 # a picture passed in the same call wins
                kw["image"] = shown["image"]
        if "image" in kw and kw["image"] is None:
            self._image = None
            try:
                self._image_label.configure(image="")
            except Exception:
                pass
            kw.pop("image")
        super().configure(require_redraw=require_redraw, **kw)
