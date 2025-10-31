import numpy as np
import json
import math
import time
import os 

# Original Scene Min and Scene Max
# SCENE_MIN = np.array([-64.92095947265625, -64.92095947265625, -64.92095947265625])
# SCENE_MAX = np.array([94.74080657958984, 94.74080657958984, 94.74080657958984])

# Since most of the time people won't go out of scene, we can start somewhere in the middle instead 
SCENE_MIN = np.array([-20, -20, -20])
SCENE_MAX = np.array([20, 20, 20])


MAX_SPLATS = 100
PROJ_MATRIX = np.eye(4)
PROJ_MATRIX_FLATTEN = [1.4564207792282104, 0, 0, 0, 0, 2.3002474308013916, 0, 0, 0, 0, -1.0020020008087158, -1, 0, 0, -0.20020020008087158, 0]
def init_projmatrix():
    if len(PROJ_MATRIX_FLATTEN) != 16:
        raise Exception("PROJMATRIX INVALID")

    for i in range(4):
        for j in range(4):
            PROJ_MATRIX[i][j] = PROJ_MATRIX_FLATTEN[i * 4 + j]

init_projmatrix()
IMAGE_WIDTH = 2666
IMAGE_HEIGHT = 1688
FOCAL_X = 1941.4088683922432
FOCAL_Y = 1941.4088683922432
TANFOV_X = 1941.4088683922432
TANFOV_Y = 1941.4088683922432

SCENE_FILENAME = "../bicycle_with_object_ids.json"
with open(SCENE_FILENAME, 'r') as file: 
    scene_data = json.load(file)
GAUSSIAN_COUNT = scene_data['gaussian_count']
SCENE_POINTS = np.array(scene_data['positions']).reshape(-1, 3) 
SCENE_COV3DS = np.array(scene_data['cov3ds']).reshape(-1, 6) 
SCENE_OPACITIES = np.array(scene_data['opacities'])

print("SCENE INITIALIZED SUCCESSFULLY.")
print("Parameters:")
print("SCENE_MIN", SCENE_MIN)
print("SCENE_MAX", SCENE_MAX)
print("PROJ_MATRIX", PROJ_MATRIX)
print("IMAGE_WIDTH", IMAGE_WIDTH)
print("IMAGE_HEIGHT", IMAGE_HEIGHT)
print("FOCAL_X", FOCAL_X)
print("FOCAL_Y", FOCAL_Y)
print("TANFOV_X", TANFOV_X)
print("TANFOV_Y", TANFOV_Y)
print("SCENE_FILENAME", SCENE_FILENAME)
print("GAUSSIAN_COUNT", GAUSSIAN_COUNT)
print("SCENE_POINTS SHAPE", SCENE_POINTS.shape)
print("SCENE_COV3DS SHAPE", SCENE_COV3DS.shape)
print("SCENE_OPACITIES SHAPE", SCENE_OPACITIES.shape)

def transformPoint4x4(point3d, matrix4):
    x = point3d[0]
    y = point3d[1]
    z = point3d[2]
    transformed = [
        matrix4[0] * x + matrix4[4] * y + matrix4[8] * z + matrix4[12],
        matrix4[1] * x + matrix4[5] * y + matrix4[9] * z + matrix4[13],
        matrix4[2] * x + matrix4[6] * y + matrix4[10] * z + matrix4[14],
        matrix4[3] * x + matrix4[7] * y + matrix4[11] * z + matrix4[15]
    ]
    return transformed
def transformPoint4x3(point3d, matrix4):
    x = point3d[0]
    y = point3d[1]
    z = point3d[2]
    transformed = [
        matrix4[0] * x + matrix4[4] * y + matrix4[8] * z + matrix4[12],
        matrix4[1] * x + matrix4[5] * y + matrix4[9] * z + matrix4[13],
        matrix4[2] * x + matrix4[6] * y + matrix4[10] * z + matrix4[14],   
    ]
    return transformed


def ndc2Pix(v, S):
    return ((v+1.0) * S - 1.0) * 0.5

def euclidean_distance(point1, point2):
    return np.linalg.norm(point1 - point2)


def computeCov2D(p_orig, FOCAL_X, FOCAL_Y, tan_fovx, tan_fovy, cov3D, VIEWMATRIX):
    t = transformPoint4x3(p_orig, VIEWMATRIX.flatten())
#     print(t)
    limx = 1.3 * tan_fovx
    limy = 1.3 * tan_fovy
    txtz = t[0] / t[2]
    tytz = t[1] / t[2]
    t[0] = min(limx, max(-limx, txtz)) * t[2]
    t[1] = min(limy, max(-limy, tytz)) * t[2]
    
    # Compute Jacobian matrix J
    J = np.array([[FOCAL_X / t[2], 0.0, -(FOCAL_X * t[0]) / (t[2] ** 2)],
                  [0.0, FOCAL_Y / t[2], -(FOCAL_Y * t[1]) / (t[2] ** 2)],
                  [0.0, 0.0, 0.0]])
#     print(J)
    
    # Compute transformation matrix T
    T = np.dot(VIEWMATRIX[:3, :3], J)
#     print(T)
    
    Vrk = np.array([[cov3D[0], cov3D[1], cov3D[2]],
                    [cov3D[1], cov3D[3], cov3D[4]],
                    [cov3D[2], cov3D[4], cov3D[5]]])
    cov = np.dot(np.transpose(T), np.dot(np.transpose(Vrk), T))

    # Apply low-pass filter
    cov[0, 0] += 0.3
    cov[1, 1] += 0.3

    return cov[0, 0], cov[0, 1], cov[1, 1]


def calculate_overlap_area(IMAGE_WIDTH, IMAGE_HEIGHT, point_image, radius):
    rect_center = (0.5*IMAGE_WIDTH, 0.5*IMAGE_HEIGHT)
    rect_width = IMAGE_WIDTH
    rect_height = IMAGE_HEIGHT
        
    rect_x_min = rect_center[0] - 0.5*rect_width
    rect_y_min = rect_center[1] - 0.5*rect_height
    
    rect_x_max = rect_center[0] + 0.5*rect_width
    rect_y_max = rect_center[1] + 0.5*rect_height
    
    square_x_min = point_image[0] - radius
    square_y_min = point_image[1] - radius
    
    square_x_max = point_image[0] + radius
    square_y_max = point_image[1] + radius 
    
    # Calculate overlap region
    overlap_x1 = max(rect_x_min, square_x_min)
    overlap_y1 = max(rect_y_min, square_y_min)
    overlap_x2 = min(rect_x_max, square_x_max)
    overlap_y2 = min(rect_y_max, square_y_max)

    # Check if there is overlap
    if overlap_x2 > overlap_x1 and overlap_y2 > overlap_y1:
        # Calculate the overlap area
        overlap_width = overlap_x2 - overlap_x1
        overlap_height = overlap_y2 - overlap_y1
        overlap_area = overlap_width * overlap_height
    else:
        # No overlap
        overlap_area = 0.0
    
    return overlap_area

def compute_utility_values(points, cov3ds, opacities, viewmatrix):
    
    """
    Compute the utility values given the points, viewmatrix, etc
    
    Args:

        points (List[floats] : A list of 3x1 array of xyz of the Gaussian splats 
        cov3ds (List[floats]): A list of 6x1 array of covariances of the Gaussian splats 
        opacities (List[floats]): A list of opacities of the Gaussian splats
        viewmatrix (List[List[floats]]) : 4x4 viewmatrix  

        
    Returns (List[Tuple(float, int)]): A list of tuple, where utilities[i][0] is the utility value
                                       of the ith splat given the user's current viewport, and utilities[i][1] == i
              
    """
    utilities_and_indexes = []
    full_proj_transform = np.matmul(np.expand_dims(viewmatrix, 0), np.expand_dims(PROJ_MATRIX, 0)).squeeze(0)
    campos = np.linalg.inv(viewmatrix)[3, :3]
    for i, (point, cov3D, alpha) in enumerate(zip(points, cov3ds, opacities)):

        p_view = transformPoint4x3(point, viewmatrix.flatten())
        p_hom = transformPoint4x4(point, full_proj_transform.flatten())
        p_w = 1.0 / (p_hom[3]+ 0.0000001)
        p_proj = [p_hom[0] * p_w, p_hom[1] * p_w, p_hom[2] * p_w]
        point_image = [ndc2Pix(p_proj[0], IMAGE_WIDTH), ndc2Pix(p_proj[1], IMAGE_HEIGHT)]
        cov = computeCov2D(point, FOCAL_X, FOCAL_Y, TANFOV_X, TANFOV_Y, cov3D, viewmatrix)
        det = (cov[0] * cov[2] - cov[1] * cov[1])
        mid = 0.5 * (cov[0] + cov[2])
        lambda1 = mid + math.sqrt(max(0.1, mid * mid - det))
        lambda2 = mid - math.sqrt(max(0.1, mid * mid - det))
        my_radius = math.ceil(3.0 * math.sqrt(max(lambda1, lambda2)))
        
        overlap = calculate_overlap_area(IMAGE_WIDTH, IMAGE_HEIGHT, point_image, my_radius)
        distance = euclidean_distance(p_view, campos)

        util_value = overlap*1/distance*alpha
        utilities_and_indexes.append((float(util_value), i))
    
    return utilities_and_indexes

def get_splats_indexes_and_utilities(points, cov3ds, opacities, viewmatrix):
    """
    Sort the utilities but only get the indexes
    
    Args:
        positions (List[floats] : A flatten (originally 3x1 array) list of xyz of the Gaussian splats 
        colors (List[floats] : A flatten (originally 3x1 array) list of colors of the Gaussian splats 
        cov3ds (List[floats]): A flatten (originally 6x1 array) list of covariances of the Gaussian splats 
        viewmatrix (List[List[floats]]) : 4x4 viewmatrix  
        
    Returns:
        list: An index of all the splats, sorted based on the utility values in descending order

    """
    print("Sorting splats...")
    start_time = time.time()
    utilities_and_indexes = compute_utility_values(points, cov3ds, opacities, viewmatrix)
    # Descending order
    utilities_and_indexes.sort(key=lambda x : -x[0])

    print(f"Took {time.time() - start_time}s to calculate and sort!")
    utility_values, indices = zip(*utilities_and_indexes)
    return list(utility_values), list(indices)


def rotation_matrix_x(angle):
    """Create a rotation matrix around the X axis (pitch)"""
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    return np.array([[1, 0, 0, 0],
                     [0, c, -s, 0],
                     [0, s, c, 0],
                     [0, 0, 0, 1]])

def rotation_matrix_y(angle):
    """Create a rotation matrix around the Y axis (yaw)"""
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    return np.array([[c, 0, s, 0],
                     [0, 1, 0, 0],
                     [-s, 0, c, 0],
                     [0, 0, 0, 1]])

def rotation_matrix_z(angle):
    """Create a rotation matrix around the Z axis (roll)"""
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    return np.array([[c, -s, 0, 0],
                     [s, c, 0, 0],
                     [0, 0, 1, 0],
                     [0, 0, 0, 1]])

def translation_matrix(x, y, z):
    """Create a translation matrix"""
    return np.array([[1, 0, 0, x],
                     [0, 1, 0, y],
                     [0, 0, 1, z],
                     [0, 0, 0, 1]])

def rotation_matrix_to_quaternion(rotation_matrix):
    r = rotation_matrix[:3, :3]  # Extract the 3x3 rotation part
    trace = np.trace(r)  # Compute the trace of the matrix
    
    if trace > 0:
        s = np.sqrt(trace + 1.0) * 2
        w = 0.25 * s
        x = (r[2, 1] - r[1, 2]) / s
        y = (r[0, 2] - r[2, 0]) / s
        z = (r[1, 0] - r[0, 1]) / s
    elif r[0, 0] > r[1, 1] and r[0, 0] > r[2, 2]:
        s = np.sqrt(1.0 + r[0, 0] - r[1, 1] - r[2, 2]) * 2
        w = (r[2, 1] - r[1, 2]) / s
        x = 0.25 * s
        y = (r[0, 1] + r[1, 0]) / s
        z = (r[0, 2] + r[2, 0]) / s
    elif r[1, 1] > r[2, 2]:
        s = np.sqrt(1.0 + r[1, 1] - r[0, 0] - r[2, 2]) * 2
        w = (r[0, 2] - r[2, 0]) / s
        x = (r[0, 1] + r[1, 0]) / s
        y = 0.25 * s
        z = (r[1, 2] + r[2, 1]) / s
    else:
        s = np.sqrt(1.0 + r[2, 2] - r[0, 0] - r[1, 1]) * 2
        w = (r[0, 1] - r[1, 0]) / s
        x = (r[0, 2] + r[2, 0]) / s
        y = (r[1, 2] + r[2, 1]) / s
        z = 0.25 * s

    return w, x, y, z

RESO = 3
# Number of scenes to generate in the x-axis
X_RESO = RESO 
# Number of scenes to generate in the y-axis
Y_RESO = RESO
# Number of scenes to generate in the z-axis
Z_RESO = RESO
# Number of scenes to generate in the pitch angle
PITCH_RESO = RESO # Rotate up and down
# Number of scenes to generate in the yaw angle
YAW_RESO = RESO # Rotate left and right
# Number of scenes to generate in the roll angle
ROLL_RESO = RESO # Tilting head left to right
ANGLE_OFFSET = 20
AVG_SECS = 1.2
DIR = f"bicycle_with_object_ids_reso_{RESO}/"
os.makedirs(DIR, exist_ok=True)

def generate_and_save_splats():
    """
    Generate splats of the scenes and save it to a json file 
    """
    print(f"Search spaces:")
    print(f"x-axis: {SCENE_MIN[0]} - {SCENE_MAX[0]} | {X_RESO} steps")
    print(f"y-axis: {SCENE_MIN[1]} - {SCENE_MAX[1]} | {Y_RESO} steps")
    print(f"z-axis: {SCENE_MIN[2]} - {SCENE_MAX[2]} | {Z_RESO} steps")
    print(f"Yaw: 0 - 180 degrees | {YAW_RESO} steps")
    print(f"Pitch: 0 - 360 degrees | {PITCH_RESO} steps")
    print(f"Roll: 0 - 180 degrees | {ROLL_RESO} steps")
    print(f"Generating {X_RESO * Y_RESO * Z_RESO * YAW_RESO * PITCH_RESO * ROLL_RESO} Viewpoints...")
    print(f"Estimated time: {X_RESO * Y_RESO * Z_RESO * YAW_RESO * PITCH_RESO * ROLL_RESO * AVG_SECS / 60} mins...")

    x_ranges = np.linspace(SCENE_MIN[0], SCENE_MAX[0], X_RESO)
    y_ranges = np.linspace(SCENE_MIN[1], SCENE_MAX[1], Y_RESO)
    z_ranges = np.linspace(SCENE_MIN[2], SCENE_MAX[2], Z_RESO)
    # Give it a little bit of offset since usually people don't turn all the way
    pitch_ranges = np.linspace(0 + ANGLE_OFFSET, 180 - ANGLE_OFFSET, PITCH_RESO)
    yaw_ranges = np.linspace(0 + ANGLE_OFFSET, 360 - ANGLE_OFFSET, YAW_RESO)
    roll_ranges = np.linspace(0 + ANGLE_OFFSET, 180 - ANGLE_OFFSET, ROLL_RESO)
    print(f"x_ranges : {x_ranges}")
    print(f"y_ranges : {z_ranges}")
    print(f"z_ranges : {z_ranges}")
    print(f"pitch_ranges : {pitch_ranges}")
    print(f"yaw_ranges : {yaw_ranges}")
    print(f"roll_ranges : {roll_ranges}")

    id = 0 
    results = []
    start_time = time.time()

    # save the resolutions in a config file for reference purposes 
    config = {
        "X_RESO": X_RESO ,
        "Y_RESO": Y_RESO,
        "Z_RESO": Z_RESO,
        "PITCH_RESO": PITCH_RESO ,
        "YAW_RESO": YAW_RESO ,
        "ROLL_RESO": ROLL_RESO,
        "ANGLE_OFFSET" : ANGLE_OFFSET,
        "x_ranges": list(x_ranges),
        "y_ranges": list(y_ranges),
        "z_ranges": list(z_ranges),
        "pitch_ranges": list(pitch_ranges),
        "yaw_ranges": list(yaw_ranges),
        "roll_ranges": list(roll_ranges),
    }

    with open(f"{DIR}config.json", 'w') as json_file:
        json.dump(config, json_file, indent=4)

    for adx, x in enumerate(x_ranges):
        for bdx, y in enumerate(y_ranges):
            for cdx, z in enumerate(z_ranges):
                for ddx, pitch in enumerate(pitch_ranges):
                    for edx, yaw in enumerate(yaw_ranges):
                        filename = f"{adx}{bdx}{cdx}{ddx}{edx}.txt"
                        for fdx, roll in enumerate(roll_ranges):
                            # Generate the view matrix for this combination
                            translation = translation_matrix(x, y, z)
                            rotation = np.dot(rotation_matrix_z(roll),
                                              np.dot(rotation_matrix_y(yaw),
                                                     rotation_matrix_x(pitch)))
                            viewmatrix = np.dot(translation, rotation)
                            utility_values, splat_ids = get_splats_indexes_and_utilities(SCENE_POINTS, SCENE_COV3DS, SCENE_OPACITIES, viewmatrix)
                            with open(f"{DIR}{filename}", "a") as file:
                                file.write(str(utility_values))
                                file.write("\n")
                                file.write(str(splat_ids))
                                file.write("\n")

                    
    end_time = time.time()
    print(f"Took {end_time - start_time}s to finish.\n")

generate_and_save_splats()



