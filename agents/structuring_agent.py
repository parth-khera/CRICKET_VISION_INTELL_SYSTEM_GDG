import random


def extract_event(vision_data: dict) -> dict:
    """Convert available visual observations into a structured cricket event."""
    if vision_data.get("status") != "success":
        return {"error": "Vision processing failed"}

    trajectory_to_line = {
        "towards_off_stump": "off",
        "towards_leg_stump": "leg",
    }
    trajectory = vision_data.get("estimated_trajectory")

    return {
        "ball_type": "unknown",
        "line": (
            trajectory_to_line.get(trajectory, "unknown")
            if isinstance(trajectory, str)
            else "unknown"
        ),
        "shot": "unknown",
        "runs": "unknown",
        "over": "unknown",
    }


def simulate_event() -> dict:
    """Generate an explicitly simulated event, separate from image analysis."""
    ball_type = random.choice(["short", "yorker", "good length", "full toss"])
    line = random.choice(["off", "leg", "middle", "wide outside off"])

    if ball_type == "short":
        shot = random.choice(["pull", "cut", "defend", "leave"])
    elif ball_type == "yorker":
        shot = random.choice(["defend", "drive"])
    else:
        shot = random.choice(["cut", "pull", "drive", "defend", "leave", "sweep"])

    return {
        "ball_type": ball_type,
        "line": line,
        "shot": shot,
        "runs": random.choice([0, 1, 2, 3, 4, 6]),
        "over": random.randint(1, 20),
        "simulated": True,
    }
