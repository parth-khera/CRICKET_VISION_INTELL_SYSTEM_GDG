import cv2
import os

def process_image(image_path: str):
    """Return deterministic image observations supported by the current CV pipeline.

    This prototype computes an edge map but does not have a trained ball detector
    or trajectory model, so those observations are explicitly reported unknown.
    """
    try:
        # Read image
        img = cv2.imread(image_path)
        if img is None:
            raise ValueError("Could not read image")
            
        # Convert to grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # Apply Canny edge detection
        edges = cv2.Canny(gray, 100, 200)
        
        # Save edge map for preview
        edge_filename = f"edge_{os.path.basename(image_path)}"
        edge_path = os.path.join("static/uploads", edge_filename)
        cv2.imwrite(edge_path, edges)
        
        return {
            "status": "success",
            "edge_map_url": f"/static/uploads/{edge_filename}",
            "detection": "unknown",
            "ball_position": None,
            "estimated_trajectory": "unknown",
        }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e)
        }
