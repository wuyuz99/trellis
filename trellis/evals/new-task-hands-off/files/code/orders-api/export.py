import csv
import io


def export_orders(orders):
    """Return the orders as CSV text."""
    out = io.StringIO()
    if not orders:
        return ""
    writer = csv.DictWriter(out, fieldnames=["id", "date", "total"])
    writer.writeheader()
    writer.writerows(orders)
    return out.getvalue()
