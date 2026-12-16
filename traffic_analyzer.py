from config import LOW_DENSITY_MAX, MEDIUM_DENSITY_MAX


def classify_density(vehicle_count):
    if vehicle_count <= LOW_DENSITY_MAX:
        return "Low Traffic"
    if vehicle_count <= MEDIUM_DENSITY_MAX:
        return "Medium Traffic"
    return "High Traffic"


def empty_counts():
    return {"Car": 0, "Motorcycle": 0, "Bus": 0, "Truck": 0}
