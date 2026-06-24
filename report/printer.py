"""
ESC/POS thermal receipt printer service.

Sends receipt data directly to the network printer,
bypassing HTML rendering entirely.
Uses python-escpos to format and transmit the receipt.

Printer: 80mm thermal (48 characters per line at font A)

python-escpos 3.x set() parameters:
    align, font, bold, underline, width, height, density,
    invert, smooth, flip, normal_textsize, double_width,
    double_height, custom_size

Key behaviour: set() only sends commands for params you
explicitly pass — unset params remain at their last value.
Use normal_textsize=True to reset from double_width/double_height.
"""

import logging
import os
from django.conf import settings
from django.utils import timezone
from escpos.printer import Network
from PIL import Image, ImageDraw, ImageFont
from base.custom_filters import currency

logger = logging.getLogger(__name__)

# 80mm thermal printer = 48 characters per line (font A)
LINE_WIDTH = 48


def _get_shop():
    """Fetch the first active Shop from the database, or None."""
    from setting.models import Shop  # pylint: disable=import-outside-toplevel
    return Shop.objects.first()


def _get_printer():
    """
    Create and return a Network printer connection.

    Reads printer_ip, printer_port, and printer_timeout from
    the Shop model in the database.
    Falls back to sensible defaults if no shop record exists.
    """
    shop = _get_shop()
    host = (shop.printer_ip if shop and shop.printer_ip
            else "192.168.1.190")
    port = (shop.printer_port if shop and shop.printer_port
            else 9100)
    timeout = (shop.printer_timeout if shop and shop.printer_timeout
               else 10)
    printer = Network(host, port=port, timeout=timeout)
    # 80mm thermal printer = 576 dots — needed for image centering
    printer.profile.profile_data["media"]["width"]["pixels"] = 576
    return printer


def _print_cursive_logo(p, text):
    """
    Generate and print a centered cursive logo image.
    Uses high-quality oversampling (2x) and thresholding to produce
    smooth curves and sharp edges, avoiding pixelation and dithering.
    Falls back to normal text if image generation/printing fails.
    """
    font_path = os.path.join(settings.BASE_DIR, "report", "fonts", "GreatVibes-Regular.ttf")
    try:
        # 80mm thermal print area is typically 576 dots
        width = 576
        height = 120
        scale = 2  # 2x oversampling for antialiased curves

        # 1. Render at 2x size in grayscale (L mode) to get smooth font curves
        img_large = Image.new("L", (width * scale, height * scale), 255)
        draw_large = ImageDraw.Draw(img_large)
        font = ImageFont.truetype(font_path, 84 * scale)

        # Calculate bounding box in 2x space
        bbox = draw_large.textbbox((0, 0), text, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        x = (width * scale - w) // 2 - bbox[0]
        y = (height * scale - h) // 2 - bbox[1]

        # Draw anti-aliased text (black on white)
        draw_large.text((x, y), text, fill=0, font=font)

        # 2. Downscale using high-quality filter (LANCZOS) to blend/smooth transitions
        try:
            resample_filter = Image.Resampling.LANCZOS
        except AttributeError:
            resample_filter = getattr(Image, "ANTIALIAS", getattr(Image, "LANCZOS", 1))

        img_scaled = img_large.resize((width, height), resample_filter)

        # 3. Threshold to pure black and white (no gray) to avoid printer dithering
        # (which makes it look pixelated)
        img_binary = img_scaled.point(lambda p: 255 if p > 127 else 0).convert("1")

        p.image(img_binary)
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.warning("Failed to print cursive header, falling back to text: %s", e)
        p.set(align="center", bold=True, double_height=True, double_width=True)
        p.text(f"{text}\n")


def _format_line(left, right="", width=LINE_WIDTH):
    """Format a left-right justified line within the given width."""
    if not right:
        return left[:width]
    space = width - len(left) - len(right)
    if space < 1:
        left = left[: width - len(right) - 1]
        space = 1
    return f"{left}{' ' * space}{right}"


def _format_cols(qty, name, date, price, width=LINE_WIDTH):
    """Format a 4-column row with spaces: Qty(3)   Item(flexible)   Date(8)   Amount(11)."""
    col_qty = str(qty)[:3].ljust(3)
    col_price = str(price)[:11].rjust(11)
    col_date = str(date)[:8].ljust(8)
    col_name_width = width - 3 - 3 - 3 - 8 - 3 - 11  # 17 characters for name when width=48
    col_name = name[:col_name_width].ljust(col_name_width)
    return f"{col_qty}   {col_name}   {col_date}   {col_price}"


def _dashed_line(width=LINE_WIDTH):
    """Return a dashed separator line."""
    return "-" * width


def _double_line(width=LINE_WIDTH):
    """Return a double-line separator."""
    return "=" * width


def print_order_receipt(order):
    """
    Print a receipt for the given Order instance.

    Connects to the thermal printer, formats the receipt
    with header, items, services, total, and footer,
    then sends it directly. No HTML involved.

    Args:
        order: Order model instance (with related items/services prefetched)

    Returns:
        dict: {"success": True/False, "message": str}
    """
    try:
        p = _get_printer()
        shop = _get_shop()

        # ── Store Header (cursive logo image) ──
        shop_name = shop.name if shop else "Shop"
        _print_cursive_logo(p, shop_name)

        # Reset to normal size for address
        p.set(align="center", bold=False, normal_textsize=True)
        if shop:
            if shop.address:
                # Print each line of the address (supports multi-line)
                for line in shop.address.strip().splitlines():
                    p.text(f"{line.strip()}\n")
            location = f"{shop.city} {shop.pincode}".strip()
            if location:
                p.text(f"{location}\n")
            if shop.phone_number:
                p.text(f"Ph: {shop.phone_number}\n")
        else:
            p.text("\n")

        p.set(align="left")
        p.text(f"{_double_line()}\n")

        # Prefetch items and services
        items = list(order.items.filter(is_deleted=False).select_related("garment_type"))
        services = list(order.services.all().select_related("service_type"))

        # Calculate overall delivery date (maximum of all items/services dates)
        dates = [item.delivery_date for item in items if item.delivery_date] + \
                [service.delivery_date for service in services if service.delivery_date]
        overall_delivery = max(dates) if dates else None

        # ── Invoice Info (full width, left-aligned) ──
        p.text(_format_line("Inv No : " + order.invoice_number,
                            "Date: " + order.order_date.strftime("%d-%m-%Y")) + "\n")

        customer_name = order.customer.name
        if len(customer_name) > 28:
            customer_name = customer_name[:28]
        p.text(_format_line("Cust   : " + customer_name,
                            "Ph: " + str(order.customer.phone_number)) + "\n")

        if overall_delivery:
            p.text(f"Deliv  : {overall_delivery.strftime('%d-%m-%Y')}\n")

        p.text(f"{_dashed_line()}\n")

        # ── Column Headers ──
        p.set(bold=True)
        p.text(_format_cols("Qty", "Item", "Date", "Amount") + "\n")
        p.set(bold=False)
        p.text(f"{_dashed_line()}\n")

        # ── Order Items ──
        for item in items:
            garment_name = item.garment_type.name
            price_str = currency(item.final_price)
            date_str = item.delivery_date.strftime('%d-%m') if item.delivery_date else "-"
            p.text(_format_cols(1, garment_name, date_str, price_str) + "\n")

            # Item number on next line (smaller font, indented)
            p.set(font="b")
            p.text(f"           {item.item_number}\n")
            p.set(font="a")

        # ── Order Services ──
        for service in services:
            svc_name = service.service_type.name
            price_str = currency(service.total_price)
            date_str = service.delivery_date.strftime('%d-%m') if service.delivery_date else "-"
            p.text(_format_cols(service.quantity, svc_name, date_str, price_str) + "\n")

        # ── Total ──
        p.text(f"{_double_line()}\n")
        p.set(bold=True, double_height=True)
        total_str = currency(order.total_amount)
        p.text(_format_line("TOTAL", total_str) + "\n")

        # Reset to normal
        p.set(bold=False, normal_textsize=True)
        p.text(f"{_double_line()}\n")

        # ── Footer ──
        p.set(align="center")
        p.text("\n")
        p.text("Thank You!\n")
        p.text("Visit Again\n")

        # Cut the paper
        p.cut()
        p.close()

        logger.info("Receipt printed successfully for order %s", order.invoice_number)
        return {"success": True, "message": f"Receipt printed for {order.invoice_number}"}

    except OSError as e:
        logger.error("Printer connection failed: %s", e)
        return {
            "success": False,
            "message": f"Printer connection failed: {e}. Check if the printer is on and connected.",
        }
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.error("Receipt printing failed for order %s: %s", order.invoice_number, e)
        return {"success": False, "message": f"Print failed: {e}"}


def _dotted_fill(label, value, width=LINE_WIDTH):
    """Format a label....value line with dot-fill between them."""
    label_str = str(label)
    value_str = str(value)
    dots_len = width - len(label_str) - len(value_str) - 2  # 2 for spaces
    if dots_len < 3:
        label_str = label_str[: width - len(value_str) - 5]
        dots_len = 3
    return f"{label_str} {'.' * dots_len} {value_str}"


def print_item_measurements(order_item):
    """
    Print measurements for an OrderItem to the thermal printer.

    Layout matches the item report design:
      - Header: "Measurements"
      - Item info: item number, garment type, order, customer, delivery date
      - Measurement table: label ..... value (in)
      - Notes section (style + special)
      - Print timestamp

    Args:
        order_item: OrderItem model instance with base_measurement prefetched

    Returns:
        dict: {"success": True/False, "message": str}
    """
    try:
        p = _get_printer()

        # ── Header ──
        p.set(align="center", bold=True, double_height=True, double_width=True)
        p.text("Measurements\n")

        p.set(align="left", bold=False, normal_textsize=True)
        p.text(f"{_double_line()}\n")

        # ── Item Info ──
        p.text(_format_line(
            f"Item   : {order_item.item_number}",
            order_item.garment_type.name
        ) + "\n")
        p.text(_format_line(
            f"Order  : {order_item.order.invoice_number}",
            f"Cust: {order_item.order.customer.name[:20]}"
        ) + "\n")
        if order_item.delivery_date:
            p.text(f"Dlvry  : {order_item.delivery_date.strftime('%d-%m-%Y')}\n")

        p.text(f"{_dashed_line()}\n")

        # ── Column Headers ──
        p.set(bold=True)
        p.text(_format_line("BODY PART", "VAL(in)") + "\n")
        p.set(bold=False)
        p.text(f"{_dashed_line()}\n")

        # ── Measurements ──
        if order_item.base_measurement:
            m_values = (
                order_item.base_measurement.values
                .select_related("field")
                .filter(
                    field__garment_links__garment_type=order_item.garment_type
                )
                .order_by("field__garment_links__display_order")
            )
            for m_val in m_values:
                label = m_val.field.display_label
                value = str(m_val.value)
                p.text(_dotted_fill(label, value) + "\n")

            if not m_values.exists():
                p.set(align="center")
                p.text("\nNo measurements\n\n")
                p.set(align="left")
        else:
            p.set(align="center")
            p.text("\nNo measurements linked\n\n")
            p.set(align="left")

        # ── Notes ──
        if order_item.style_notes or order_item.special_notes:
            p.text(f"{_dashed_line()}\n")
            p.set(bold=True)
            p.text("Notes:\n")
            p.set(bold=False)
            if order_item.style_notes:
                # Word-wrap long notes to fit line width
                note = f"- {order_item.style_notes}"
                while note:
                    p.text(note[:LINE_WIDTH] + "\n")
                    note = note[LINE_WIDTH:]
            if order_item.special_notes:
                note = f"- {order_item.special_notes}"
                while note:
                    p.text(note[:LINE_WIDTH] + "\n")
                    note = note[LINE_WIDTH:]

        # ── Footer ──
        p.text(f"{_dashed_line()}\n")
        p.set(align="center")
        p.text(f"Printed: {timezone.now().strftime('%d-%m-%Y %H:%M')}\n")
        p.text("\n\n")

        p.cut()
        p.close()

        logger.info("Measurements printed for item %s", order_item.item_number)
        return {"success": True, "message": f"Measurements printed for {order_item.item_number}"}

    except OSError as e:
        logger.error("Printer connection failed: %s", e)
        return {
            "success": False,
            "message": f"Printer connection failed: {e}. Check if the printer is on and connected.",
        }
    except Exception as e:  # pylint: disable=broad-exception-caught
        logger.error("Measurement printing failed for item %s: %s", order_item.item_number, e)
        return {"success": False, "message": f"Print failed: {e}"}
