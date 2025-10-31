from flask import Flask, request, jsonify, Response , stream_with_context
from io import BytesIO
import numpy as np
import struct
import json
import os
import time
import random
import math
from flask_socketio import SocketIO, emit
from threading import Lock, Event, Thread
import subprocess
from scheduler.BandwidthPredictor import BandwidthPredictor
from collections import defaultdict
from scheduler.SplatSelector import SplatSelector
# from scheduler.ViewportPredictor import TimeBasedViewportPredictor, ViewportPredictor
from scheduler.ViewportPredictor import ViewportPredictor
from file_chunking.FileChunker import FileChunker
import torch

# file_chunker = FileChunker()
# file_chunker_segmented = FileChunker("bicycle_with_object_ids_reso_3")

# Set to True to use file_chunking
use_file_chunking = False 

bandwidth_predictor = BandwidthPredictor()
# viewport_predictor = TimeBasedViewportPredictor()
viewport_predictor = ViewportPredictor()
DEFAULT_SCENE = 'bicycle.json'
sort_lock = Lock()
WAITING_THREADS_lock = Lock()
load_lock = Lock()
WAITING_THREADS = 0

app = Flask(__name__)
from flask_cors import CORS

app = Flask(__name__)
CORS(app, expose_headers=["X-Latency-ms"])  # allow cross domain request?
socketio = SocketIO(app, cors_allowed_origins="*")

scene_min = np.array([float('inf')] * 3)
scene_max = np.array([-float('inf')] * 3)
is_first_path=True
DATA_FILENAME_PREFIX = "viewport_data.json"
LATENCY = 0 
BANDWIDTH = 125000
SIMULATE_TRAFFIC_FILEPATH = "toxiproxy/simulate_traffic.sh"
DOWNLOAD_BANDWIDTH = 0 
SPLAT_SIZE = 104 # bytes
NUM_OF_LAYERS = 4
GAUSSIAN_SIZE_IN_BYTES = 104 # (1 + 3 + 3 + 6) * 8 bytes = 104 bytes # This is tentative, might not be accurate 
object_id_to_size_in_bytes = defaultdict(int)
# In case we want to debug the objects being sent back 
object_id_to_colors = {i: np.array([random.uniform(0, 1) for _ in range(3)]) for i in range(256)}
# The object id to its respective layer
spalt_id_to_layer_id = defaultdict(int)
object_and_layer_id_to_splat_ids = defaultdict(list)
VISUALIZE_SEGMENTATION = False

def calculate_objects_size(object_ids):
    """
    Given an object_ids list, consturct the size of each object
    """
    global object_id_to_size_in_bytes

    for object_id in object_ids:
        object_id_to_size_in_bytes[int(object_id)] += GAUSSIAN_SIZE_IN_BYTES

"""
THE FOLLOWING GLOBAL VARIABLES WILL BE CONTINUOUSLY 
UPDATED BY THE CLIENT USING A WEBSOCKET

VIEWMATRIX (List[List[float]]): a 4x4 viewmatrix given by the client
PROJMATRIX (List[List[float]]): a 4x4 projection matrix given by the client
IMAGE_WIDTH (int): A.k.a scene width, the width of the scene, this is needed to calculate
                how much each point overlap with the scene
IMAGE_HEIGHT (int): A.k.a scene height, the height of the scene, this is needed to calculate
                    how much each point overlap with the scene
// The following 4 variables can be hardcoded if we are only using Meta Quest 3
// But not really recommended

FOCAL_X (float) : FOCAL_X of the viewport 
FOCAL_Y (float) : FOCAL_Y of the viewport
TANFOVX (float) : TANFOVX of the viewport
TANFOVY (float) : TANFOVY of the viewport
SCENE_POINTS (List[List[floats]]) : a list of 3x1 array representing the xyz positions of the splats of the current scene
SCENE_COV3DS (List[List[floats]]) : a list of 6x1 array representing the covariances of the splats of the current scene
SCENE_OPACITIES (List[floats]) : an array representing the opacities of the splats of the current scene
SORTED_INDICES (List[int]) : The newest sorted splats based on the newest utility values
SORTED_INDICES_CURR_POS (int) : The current pointer of the SORTED_INDICES
SENT_SPLATS (Set) : The set containing the ids of all the sent splats
"""
VIEWMATRIX = None
PROJMATRIX = None
IMAGE_WIDTH = 0
IMAGE_HEIGHT = 0
FOCAL_X = 0
FOCAL_Y = 0
TANFOVX = 0
TANFOVY = 0
SCENE_POINTS = None
SCENE_COV3DS = None
SCENE_OPACITIES = None
OBJECT_IDS = None
LAYER_IDS = None
SORTED_INDICES = []
SORTED_INDICES_CURR_POS = 0
SENT_SPLATS = set()

PING = 0
CURR_LAYER_SPLATS = set()
LAYER_SIZE = 45000 # For bicycle scene
CURR_LAYER_ID = 0 # Current layer id
LAYER_NUM = 2 # Number of layers
SEND_FINISHED = False # whether the sending is finished or not
CASE_ID = 3 # case number for the current solver
BATCH_ID_ACK = 0 # batch_id that the client received
TARGET_BATCH_ID_ACK = 0 # batch_id that the client should receive by the end of next second
BATCH_SIZE = 0 # how many splats per batch

def rand_splats(a, b):
    """
    Returns a randomized list of integers from a (inclusive) to b (exclusive).
    Used to simulate splats order for debug purpose
    
    Args:
        a (int): The start of the range (inclusive).
        b (int): The end of the range (exclusive).
        
    Returns:
        list: A randomized list of integers in the specified range.
    """
    if a >= b:
        return []  # Return an empty list if the range is invalid

    range_list = list(range(a, b))
    random.shuffle(range_list)
    return range_list

def sigmoid(x):
    return 1 / (1 + np.exp(-x))

def compute_cov3d(scale, mod, rot):
    # Compute scaling matrix
    S = np.diag([mod * scale[0], mod * scale[1], mod * scale[2]])

    # Quaternion to rotation matrix
    r, x, y, z = rot
    R = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - r * z), 2 * (x * z + r * y)],
        [2 * (x * y + r * z), 1 - 2 * (x * x + z * z), 2 * (y * z - r * x)],
        [2 * (x * z - r * y), 2 * (y * z + r * x), 1 - 2 * (x * x + y * y)]
    ])

    # Compute 3D world covariance matrix Sigma
    # M = S @ R
    M = R @ S
    # Sigma = M.T @ M
    Sigma = M @ M.T

    # Covariance is symmetric, only store upper triangular part
    cov3d = [Sigma[0, 0], Sigma[0, 1], Sigma[0, 2], Sigma[1, 1], Sigma[1, 2], Sigma[2, 2]]
    return cov3d

def sort_by_opacity_and_size(opacities, colors, positions, cov3ds, scales):
    """
    sort based on both opacity and size
    
    params:
        opacities (np.ndarray): length of n
        colors (np.ndarray): length of 3 * n
        positions (np.ndarray): length of 3 * n
        cov3ds (list): length of 6 * n
        scales (np.ndarray): length of 3 * n
        
    return:
        tuple: sorted (opacities, colors, positions, cov3ds, scales)
    """
    # calculate the size of each splat：x * y * z
    scales_reshaped = scales.reshape(-1, 3)  # reshape the scales to [n, 3]
    size = np.prod(scales_reshaped, axis=1)
    
    # U = opacity * size
    utility_values = opacities * size
    
    # get the sorted index based on the utility
    sorted_indices = np.argsort(utility_values)[::-1]
    
    # sort the data based on the sorted index
    sorted_opacities = opacities[sorted_indices]
    sorted_colors = colors.reshape(-1, 3)[sorted_indices].flatten()
    sorted_positions = positions.reshape(-1, 3)[sorted_indices].flatten()
    sorted_cov3ds = np.array(cov3ds).reshape(-1, 6)[sorted_indices].flatten().tolist()
    sorted_scales = scales_reshaped[sorted_indices].flatten()
    
    return sorted_opacities, sorted_colors, sorted_positions, sorted_cov3ds, sorted_scales


def sort_by_brightness(opacities, colors, positions, cov3ds):
    """
    sort based on the splat brightness
    
    params:
        opacities (np.ndarray): length of n
        colors (np.ndarray): length of 3 * n
        positions (np.ndarray): length of 3 * n
        cov3ds (list): length of 6 * n
        
    return:
        tuple: sorted (opacities, colors, positions, cov3ds)
    """
    # get the RGB values
    colors_reshaped = colors.reshape(-1, 3)  # reshape the colors to [n, 3]
    
    # calculate the brightness
    brightness = (
        0.299 * colors_reshaped[:, 0] +  # R
        0.587 * colors_reshaped[:, 1] +  # G
        0.114 * colors_reshaped[:, 2]    # B
    )
    
    # get the sorted index
    sorted_indices = np.argsort(brightness)[::-1]
    
    # sort the data based on the index
    sorted_opacities = opacities[sorted_indices]
    sorted_colors = colors_reshaped[sorted_indices].flatten()
    sorted_positions = positions.reshape(-1, 3)[sorted_indices].flatten()
    sorted_cov3ds = np.array(cov3ds).reshape(-1, 6)[sorted_indices].flatten().tolist()
    
    return sorted_opacities, sorted_colors, sorted_positions, sorted_cov3ds


def sort_by_scale(opacities, colors, positions, cov3ds, scales):
    """
    sort based on the splat's size
    
    params:
        opacities (np.ndarray): length of n
        colors (np.ndarray): length of 3 * n
        positions (np.ndarray): length of 3 * n
        cov3ds (list): length of 6 * n
        scales (np.ndarray): length of 3 * n (every 3 values is a splat's [x, y, z])
        
    return:
        tuple: sorted (opacities, colors, positions, cov3ds, scales)
    """
    # calculate the utility of each splat U = x * y * z
    scales_reshaped = scales.reshape(-1, 3)  # reshape the scales to [n, 3]
    utility_values = np.prod(scales_reshaped, axis=1)  # calculate the size of each splat
    
    # get the sorted index
    sorted_indices = np.argsort(utility_values)[::-1]
    
    # sort the data based on the index
    sorted_opacities = opacities[sorted_indices]
    sorted_colors = colors.reshape(-1, 3)[sorted_indices].flatten()
    sorted_positions = positions.reshape(-1, 3)[sorted_indices].flatten()
    sorted_cov3ds = np.array(cov3ds).reshape(-1, 6)[sorted_indices].flatten().tolist()
    sorted_scales = scales_reshaped[sorted_indices].flatten()
    
    return sorted_opacities, sorted_colors, sorted_positions, sorted_cov3ds, sorted_scales


def sort_data(opacities, colors, positions, cov3ds):
    """
    sorting based on the opacities (descending)
    
    params:
        opacities (np.ndarray): length of n
        colors (np.ndarray): length of 3 * n
        positions (np.ndarray): length of 3 * n
        cov3ds (list): length of 6 * n
        
    return:
        tuple: sorted (opacities, colors, positions, cov3ds)
    """
    # the the sorting index
    sorted_indices = np.argsort(opacities)[::-1]
    
    # resort the data based on the utility function
    sorted_opacities = opacities[sorted_indices]
    sorted_colors = colors.reshape(-1, 3)[sorted_indices].flatten()
    sorted_positions = positions.reshape(-1, 3)[sorted_indices].flatten()
    sorted_cov3ds = np.array(cov3ds).reshape(-1, 6)[sorted_indices].flatten().tolist()
    return sorted_opacities, sorted_colors, sorted_positions, sorted_cov3ds


@app.route('/api/viewport_data', methods=['POST'])
def viewport_data():
    # TODO: This function may not be used
    try:
        required_fields = ['width', 'height', 'position', 'rotation', 'fy', 'fx', 'timestamp']
        data = request.get_json()
        new_data = {}   

        for field in required_fields:
            if field not in data:
                print(f"Field f{field} is missing!")
                return Response(
                    response=json.dumps({'message': f'Missing required field: {field}'}),
                    status=400,
                    mimetype='application/json'
                )
            new_data[field] = data[field]

        print("new data", new_data)

        filename = f'{DATA_FILENAME_PREFIX}_{str(new_data["timestamp"])}.json'
        if os.path.exists(filename):
            with open(filename, 'r') as json_file:
                try:
                    existing_data = json.load(json_file)
                    id = int(existing_data[-1]['id']) + 1 
                except json.JSONDecodeError:
                    existing_data = []  
                    id = 0
        else:
            print(f"{filename} not found, creating a new one...")
            existing_data = [] 
            id = 0 
        
        new_data['id'] = id

        existing_data.append(new_data)

        with open(filename, 'w') as json_file:
            json.dump(existing_data, json_file, indent=2)

        return Response(
            response=json.dumps({"message": "Viewport data added/appended sucessfully"}),  
            status=200,
            mimetype='application/json'
        )

    except Exception as e:
        print(f"Error: {e}")
        return Response(
            response=json.dumps({'message': 'Error occurred when writing viewport data', 'error': str(e)}),
            status=500,
            mimetype='application/json'
        )


def send_splats_finished():
    print("Splats finished, telling client to stop...")
    socketio.emit("splats_sent_finished", {"message": "Finished sending all the splats!"})

@app.route('/api/ping', methods=['GET'])
def ping():
    return Response(status=204)


@app.route('/api/run_script', methods=['POST'])
def run_script():
    global LATENCY, BANDWIDTH

    data = request.get_json()
    latency = data.get("latency", None)  # Default latency to 0 if not provided
    bandwidth = data.get("bandwidth", None)  # Default bandwidth to 0 if not provided
    if not latency and not bandwidth:
        return Response(
            response=json.dumps({'message': f'At least one of bandwidth or latency must be provided.'}),
            status=404,
            mimetype='application/json'
        )
    if not latency:
        latency = LATENCY
    else:
        LATENCY = latency

    if not bandwidth:
        bandwidth = BANDWIDTH
    else:
        BANDWIDTH = bandwidth


    # Construct the command with additional arguments (latency and bandwidth)
    command = ["bash", SIMULATE_TRAFFIC_FILEPATH]

    print("latency is", latency)
    print("bandwidth is", bandwidth)
    command.append(f"-l")
    command.append(str(latency))
    command.append(f"-b")
    command.append(str(bandwidth))

    try:
        subprocess.run(command, check=True)
        return Response(
                    response=json.dumps({'message': f'Script executed successfully.'}),
                    status=200,
                    mimetype='application/json'
                )
    except subprocess.CalledProcessError as e:
        return Response(
                    response=json.dumps({'message': f'Script execution failed.'}),
                    status=500,
                    mimetype='application/json'
                )
    

stop_event = Event()
current_thread = None

@app.route('/api/simulate_bandwidth_traces', methods=['POST'])
def simulate_bandwidth_traces():
    global BANDWIDTH, stop_event, current_thread

    # Stop the signal if the request is made again 
    if current_thread and current_thread.is_alive():
        stop_event.set()       
        current_thread.join()  
        stop_event.clear()     


    data = request.get_json()
    filename = data.get("filename", None) 
    if not filename:
        return Response(
            response=json.dumps({'message': f'filename is not specified.'}),
            status=404,
            mimetype='application/json'
        )

    def run_simulation():
        global BANDWIDTH
        with open(filename, "r") as f:

            try:
                for line in f:
                    if stop_event.is_set():
                        print("A new requests come in, terminating previous run_simulation...")
                        break
                    # NOTE: might need to change to float
                    bandwidth = int(float(line.strip()) / 8 * 1000)
                    BANDWIDTH = bandwidth
                    print("bandwidth", bandwidth)
                    # Construct the command with additional arguments (latency and bandwidth)
                    command = ["bash", "toxiproxy/update_bandwidth.sh"]

                    command.append(f"-b")
                    command.append(str(bandwidth))

                    subprocess.run(command, check=True)
                    time.sleep(1)  # run each line every second 
            except Exception as e:
                print("Exception in run_simulation", e)
                return Response(
                            response=json.dumps({'message': f'Script execution failed.'}),
                            status=500,
                            mimetype='application/json'
                        )

    current_thread = Thread(target=run_simulation)
    current_thread.start()

    return Response(
                response=json.dumps({'message': f'Script executed successfully.'}),
                status=200,
                mimetype='application/json'
            )
            
            
    
CHUNK_SIZE = 1 * 1024 * 1024
data = b'0' * CHUNK_SIZE  # 1MB
@app.route('/api/bandwidth_test', methods=['GET'])
def bandwidth_test():
    global LATENCY 
    # RTT 
    response = Response(data, status=200, content_type='application/octet-stream')

    response.headers['X-Latency-ms'] = str(LATENCY)

    return response

@socketio.on('bandwidth_test')
def handle_bandwidth_test():
    while True:
        data = os.urandom(CHUNK_SIZE) 
        start_time = time.time()
        socketio.emit("bandwidth_test", {'data': data, 'start_time': start_time, 'latency': LATENCY})
        time.sleep(bandwidth_predictor.unit / 1000 )  

@app.route('/api/latency', methods=['GET'])
def latency():
    return jsonify({"message": ""}), 200

def convert_to_bool(bool_):
    if str(bool_).lower() == "false":
        return False 

    return True 

def change_to_segmentation_color(colors, object_ids):
    """
    Change the colors to segmentation colors for visualization/debuggin purposes
    """

    colors = colors.reshape(-1, 3)
    
    for i, object_id in enumerate(object_ids):
        colors[i, :] = object_id_to_colors[int(object_id)]

    # Alternatively, we can visualize only the top 10 objects 
    # for i, object_id in enumerate(object_ids):
    #     count[object_id] += 1 
    
    # sorted_object_ids = list(map(lambda x : int(x[0]), sorted(count.items(), key=lambda x : -x[1])))
    # nums_to_visualize = 10 
    # offset = 15
    # sorted_object_ids_set = set(sorted_object_ids[offset:offset+nums_to_visualize])

    
    # for i, object_id in enumerate(object_ids):
    #     if int(object_id) not in sorted_object_ids_set:
    #         continue 
    #     count[object_id] += 1 
    #     print("before", colors[i], "after", object_id_to_colors[int(object_id)])
    #     colors[i] = object_id_to_colors[int(object_id)]

    colors = colors.reshape(-1)
    return colors


def get_layered_splat_ids():
    
    """
    object_ids (List[int]) : A list of the class id of each gaussian splat (0 - 255)
    object_ids ()

    Return the ids of the splats that need to be downloaded 
    """
    global VIEWMATRIX

    assert LAYER_IDS is not None, f"LAYER_IDS cannot be None!"
    assert OBJECT_IDS is not None, f"OBJECT_IDS cannot be None!"

    splat_id_to_utilities = {}
    # utilities_and_indexes = np.array(utilities_and_indexes)
    # unsent_indexes = utilities_and_indexes[:, 1].astype(int)
    # print("unsent_indexes: ", unsent_indexes)
    num_objects = 256 
    num_layers = 4 
    util = np.zeros((num_objects, num_layers))
    size = np.zeros((num_objects, num_layers)) 
    start_time = time.time()
    if use_file_chunking:
        print("Using file_chunking method...")
        utilities_and_indexes = file_chunker_segmented.get_utility_values_and_splat_ids_from_viewmatrix(VIEWMATRIX)
        print("calcualted utility_and_indexes...")
        indexes = utilities_and_indexes[1]
        unsent_indexes = list(filter(lambda x : x not in SENT_SPLATS, indexes))
        print(f"calcualted unsent_indexes... {len(unsent_indexes)}")

        for idx, splat_idx in enumerate(unsent_indexes):
            splat_id_to_utilities[splat_idx] = utilities_and_indexes[0][idx]
            layer_id = LAYER_IDS[splat_idx]
            object_id = OBJECT_IDS[splat_idx]
            # util[object_id, layer_id] += utilities_and_indexes[idx][0] / NORMALIZE_FACTOR
            util[object_id, layer_id] += utilities_and_indexes[0][idx]
            # num of splats as the unit of the size matrix
            size[object_id, layer_id] += 1 # instead of SPLAT_SIZE, we add the frequency instaed
        print("calcualted size and util...")
    else:
        # utilities_and_indexes = compute_utility_values(SCENE_POINTS, SCENE_COV3DS, SCENE_OPACITIES, SENT_SPLATS)
        start_time = time.time()
        if torch.cuda.is_available():
            utilities_and_indexes = compute_utility_values_torch(SCENE_POINTS, SCENE_COV3DS, SCENE_OPACITIES, SENT_SPLATS)
        else:
            utilities_and_indexes = compute_utility_values(SCENE_POINTS, SCENE_COV3DS, SCENE_OPACITIES, SENT_SPLATS)
        print(f"Took {time.time() - start_time}s to calculate the utility of ", len(SCENE_POINTS)-len(SENT_SPLATS), " splats.")
        # print("utilities_and_indexes: ", utilities_and_indexes)
        unsent_indexes = list(map(lambda x : x[1], utilities_and_indexes))
        # NOTE: normalizing the utility will not imrpove the efficiency
        # NORMALIZE_FACTOR = 1024 # We convert to KB to speed up the algorithm
        # Now fill up the util and size matrix, ignoring splats that are sent 
        for idx, splat_idx in enumerate(unsent_indexes):
            splat_id_to_utilities[splat_idx] = utilities_and_indexes[idx][0]
            layer_id = LAYER_IDS[splat_idx]
            object_id = OBJECT_IDS[splat_idx]
            # util[object_id, layer_id] += utilities_and_indexes[idx][0] / NORMALIZE_FACTOR
            util[object_id, layer_id] += utilities_and_indexes[idx][0]
            # num of splats as the unit of the size matrix
            size[object_id, layer_id] += 1 # instead of SPLAT_SIZE, we add the frequency instaed
    # Intify everything 
    # normalization_constant = 6000 # 6000 splats per second 
    # budget_in_mbps = 1
    # Now 1 unit represent normalization_constant splats
    budget_in_mbps = bandwidth_predictor.get_predicted_bandwidth()
    print("Predicted bw: ", budget_in_mbps) # in Mbps
    # budget = int(budget_in_mbps * 1024 * 1024 / SPLAT_SIZE / normalization_constant) 
    budget = int(budget_in_mbps * 1024 * 1024 / (8*SPLAT_SIZE) ) # use num of splats as busget
    print("budget:", budget)
    util = np.cumsum(util, axis=1) 
    size = np.cumsum(size, axis=1) 
    # size /= normalization_constant
    # print("mean frequency is", np.mean(frequency, axis=0))
    util = util.astype(int).tolist()
    size = size.astype(int).tolist()
    # print("util: ", util)
    # print("size: ", size)
    ss = SplatSelector(util, size, budget)
    
    objects_to_download = ss.solve_multiple_choice_knapsack()

    print("First 100 objects_to_download: ", objects_to_download[:100])

    splat_ids_to_send_back = [] 
    N = len(objects_to_download) # should be 256
    M = len(objects_to_download[0]) # should be 4
    for n in range(N):
        for m in range(M):
            # If this is a 0, the next layer will also be 0
            if objects_to_download[n][m] == 0:
                break  

            object_id = n 
            layer_id = m
            splat_ids_to_send_back.extend(object_and_layer_id_to_splat_ids[(object_id, layer_id)])
    
    print("len of splat_ids_to_send_back: ", len(splat_ids_to_send_back))
    # It's possible that the splats that were sent back before was used in sorting, which can cause a key error 
    # So we can filter out the ones that are in SENT_INDICES
    splat_ids_to_send_back = list(filter(lambda x : x not in SENT_SPLATS, splat_ids_to_send_back))


    splat_ids_to_send_back.sort(key=lambda x: -splat_id_to_utilities[x])
    end_time = time.time()
    print(f"get_layered_splat_ids took {end_time - start_time}s")
    return splat_ids_to_send_back

def get_layer_id_from_splat_id(splat_id, gaussian_count):
    global NUM_OF_LAYERS
    num_gaussians_per_layer = gaussian_count // 4 
    return min(splat_id // num_gaussians_per_layer , NUM_OF_LAYERS - 1)

def calculate_object_and_layer_id_to_splat_ids(object_ids, gaussian_count):
    global object_and_layer_id_to_splat_ids
    print("gaussian_count", gaussian_count)
    # NOTE: This assumes the layer is sorted! first 25% is layer 0, next 25% is layer 1 and so on 
    for splat_id, object_id in enumerate(object_ids):
        # (3, 1) -> [1, 5, 21, 99, ...]
        layer_id = get_layer_id_from_splat_id(splat_id, gaussian_count)
        object_and_layer_id_to_splat_ids[(object_id, layer_id)].append(splat_id)
    
@app.route('/api/load_scene', methods=['GET'])
def load_scene():
    print("load_scene triggered")
    
    global SENT_SPLATS, SCENE_POINTS, SCENE_OPACITIES, SCENE_COV3DS, SORTED_INDICES, SORTED_INDICES_CURR_POS, CURR_LAYER_SPLATS, LAYER_SIZE, CURR_LAYER_ID, LAYER_NUM, SEND_FINISHED, OBJECT_IDS, LAYER_IDS, CASE_ID
    CASE_ID = 3
    scene = request.args.get('scene', None)  # Get 'param1' value
    print("loading scene: ", scene)
    
    if not scene:
        return jsonify({"error": "Scene is not found present in the query parameter"}), 404
    
    # scene_file = f'{scene}.json'
    scene_file = f'{scene}_180k_layer.json'
    # scene_file = f'building.json'
    # scene_file = f'garden.json'

    try:
        with open(scene_file, 'r') as file: # change to the json file name that you want to load
            scene_data = json.load(file)
    except FileNotFoundError:
        return jsonify({"error": f"File {scene_file} not found"}), 404
    
    print("Start reading data")
    start_time_load=time.time()
    opacities = np.array(scene_data['opacities'])
    colors = np.array(scene_data['colors'])
    positions = np.array(scene_data['positions'])
    cov3ds = np.array(scene_data['cov3ds'])
    gaussian_count = scene_data['gaussian_count']
    print("Finished reading data")
    print("Time elapsed for loading:", round((time.time() - start_time_load)*1000,2), "ms")
    SCENE_POINTS = positions.reshape(-1, 3).copy() 
    SCENE_COV3DS = cov3ds.reshape(-1, 6).copy()
    SCENE_OPACITIES = opacities.copy()
    SORTED_INDICES = []
    SORTED_INDICES_CURR_POS = 0
    SENT_SPLATS = set() # reset the sent splats if the server restarts
    # LAYER_SIZE = gaussian_count # For bicycle scene
    print("gaussian_count: ", gaussian_count)
    LAYER_SIZE = 45000 # For bicycle scene
    # LAYER_SIZE = 90000 # For bicycle scene
    CURR_LAYER_ID = 0 # Current layer id
    # NOTE: Making LAYER_NUM = 1 for now
    # LAYER_NUM = 1 # Number of layers
    LAYER_NUM = gaussian_count//LAYER_SIZE # Number of layers
    CURR_LAYER_SPLATS = set(range(0, (CURR_LAYER_ID+1)*LAYER_SIZE)) # does not include (CURR_LAYER_ID+1)*LAYER_SIZE)
    SEND_FINISHED = False

    def get_splats(opacities, colors, positions, cov3ds, batch_indices):
        
        """
        A helper function to get the splats batch from the batch_indices

        Args:
        
        positions (List[floats] : A flatten (originally 3x1 array) list of xyz of the Gaussian splats 
        colors (List[floats] : A flatten (originally 3x1 array) list of colors of the Gaussian splats 
        cov3ds (List[floats]): A flatten (originally 6x1 array) list of covariances of the Gaussian splats 
        opacities (List[floats]): A list of opacities of the Gaussian splats
        batch_indices (List[int]): The ids of the splats.

        Returns:
        The batched positions, colors, opacities, and cov3ds
        """
        if not batch_indices:
            return [], [], [], []
            # return [], [], np.array([]), []
        opacities_batch = opacities[batch_indices].tolist()
        colors_batch = colors[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in batch_indices])].tolist()
        positions_batch = positions[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in batch_indices])]
        cov3ds_batch = cov3ds[np.concatenate([[6 * i, 6 * i + 1, 6 * i + 2, 6 * i + 3, 6 * i + 4, 6 * i + 5] for i in batch_indices])].tolist()
        return opacities_batch, colors_batch, positions_batch, cov3ds_batch
    
    def generate_batches(batch_size, gaussian_count):
        nonlocal opacities, colors, positions, cov3ds
        global scene_min, scene_max, is_first_path, VIEWMATRIX
        # Shared states with the socket
        global SORTED_INDICES, SORTED_INDICES_CURR_POS, SENT_SPLATS, CURR_LAYER_SPLATS, LAYER_SIZE, CURR_LAYER_ID, LAYER_NUM, SEND_FINISHED, BATCH_ID_ACK, TARGET_BATCH_ID_ACK, BATCH_SIZE
        start_time = time.time()
        curr_size = 0
        batch_id=0 # keep track of the batch_id sent
        with sort_lock:
            # Start with a random order if it's not already sorted
            # Since sorting has a chance of happening beforehand we need to also lock this!
            if not SORTED_INDICES:
                print("No ordering available, generating random ordering")
                SORTED_INDICES = rand_splats(CURR_LAYER_ID*LAYER_SIZE, (CURR_LAYER_ID+1)*LAYER_SIZE) # generate a random gaussian order
                # SORTED_INDICES = rand_splats(0, gaussian_count) # generate a random gaussian order
        
        BATCH_SIZE = batch_size
        print("current batch size - ", batch_size)
        # Keep sending as long as there's splats left
        while len(SENT_SPLATS) != gaussian_count:
            """
            OVERALL FLOW:

            (SSE THREAD)
            1. Update the global SENT_SPLATS so that the SOCKET THREAD can sort properly 
            2. Send a batch
            3. In the next loop, SSE THREAD will always use the newest global SORTED_INDICES sorted by SOCKET THREAD
            4. Repeat 1 - 3 until no splats left

            (SOCKET THREAD)
            1. Sort the global SORTED_INDICES array as soon as there's new data coming in 
            2. Update the global SORTED_INDICES_CURR_POS so we start at the correct position
            
            (NEED TO BE TESTED) What happens if the next new data comes in but the socket is still sorting? Is it blocking?
            """
            # curr_size = 0 # data size sent in the current time window, used for bandwidth calculation
            # latest_bw = bandwidth_predictor.get_predicted_bandwidth() # megabits per second
            # latest_bw_bytes = latest_bw * 1024 * 1024 / 8
            # print("latest_bw_bytes - ", latest_bw_bytes)
            # batch_size = int(latest_bw_bytes // SPLAT_SIZE) # dynamically determine the current batch_size
            
            # print("current batch size - ", batch_size)
                
            with sort_lock:
                # print("Len of SENT_SPLATS", len(SENT_SPLATS))
                batch_indices = SORTED_INDICES[SORTED_INDICES_CURR_POS:SORTED_INDICES_CURR_POS+batch_size]
                # Mark these indices as sent
                SENT_SPLATS.update(batch_indices)
                # print(SORTED_INDICES_CURR_POS)
                # print("SORTED_INDICES_CURR_POS: ", SORTED_INDICES_CURR_POS, "len(SORTED_INDICES):", len(SORTED_INDICES))
                # print("ratio: ",len(SENT_SPLATS)," : ", gaussian_count)
                # print("len(SENT_SPLATS)", len(SENT_SPLATS))
                # print("len(CURR_LAYER_SPLATS):", len(CURR_LAYER_SPLATS))
                CURR_LAYER_SPLATS.difference_update(batch_indices)
                SORTED_INDICES_CURR_POS += batch_size
                if len(CURR_LAYER_SPLATS) == 0 and CURR_LAYER_ID<=LAYER_NUM-1:
                    CURR_LAYER_ID += 1 # Current layer id
                    SORTED_INDICES = rand_splats(CURR_LAYER_ID*LAYER_SIZE, min(gaussian_count, (CURR_LAYER_ID+1)*LAYER_SIZE)) # generate a random gaussian order
                    CURR_LAYER_SPLATS = set(range(CURR_LAYER_ID*LAYER_SIZE, (CURR_LAYER_ID+1)*LAYER_SIZE))
                    SORTED_INDICES_CURR_POS = 0
                    print("new len(CURR_LAYER_SPLATS):", len(CURR_LAYER_SPLATS))
                
            # Form the current batch
            opacities_batch, colors_batch, \
                positions_batch, cov3ds_batch = get_splats(opacities, colors, positions, cov3ds, batch_indices)
            
            # update scene_max and scene_min
            for position in positions_batch:
                scene_min = np.minimum(scene_min, position)
                scene_max = np.maximum(scene_max, position)
            scene_min_batch = scene_min.tolist()
            scene_max_batch = scene_max.tolist()
            positions_batch = positions_batch.tolist()
            count = len(batch_indices)

            data = {
                # 'is_path': False,
                'gaussians': {
                    'colors': colors_batch,
                    'cov3Ds': cov3ds_batch,
                    'opacities': opacities_batch,
                    'positions': positions_batch,
                    'count': count,
                    'sceneMin': scene_min_batch,
                    'sceneMax': scene_max_batch,
                    'total_gs_num': gaussian_count,
                    'batch_id': batch_id,
                }
                # # Include the timestamp for bw calcualtion
                # "type" : "gaussian",
                # "timestamps" : time.time()
            }
            json_data = json.dumps(data)

            # Calculate the size of the full SSE message
            sse_message = f"data: {json_data}\n\n"
            # total_size = len(sse_message.encode('utf-8'))  # Calculate the size in bytes
            # curr_size += total_size
            
            # first send a start time back to the user
            time_data = json.dumps({
                "type" : "timestamps",
                # "timestamps" : time.time()
            })
            time_message = f"data: {time_data}\n\n"
            yield time_message
            # start_time = time.time()
            yield sse_message # yield sse_message in does not wait for the client to fully receive or process the data before continuing.
            batch_id = batch_id+1
            print("current batch_id: ", batch_id, " TARGET_BATCH_ID_ACK: ", TARGET_BATCH_ID_ACK)
            # flow control
            while batch_id>TARGET_BATCH_ID_ACK+1:
                print("wait before sending next batch")
                time.sleep(0.1)
            
            # Estimate the upload bandwidth every loop
            # elapsed_time = time.time() - start_time
            # if elapsed_time > 0:
            #     bandwidth_bps = (len(sse_message.encode('utf-8')) * 8) / elapsed_time  # Bandwidth in bits per second
            #     bandwidth_mbps = bandwidth_bps / (1024*1024)  # Convert to Mbps
            #     print(f"Upload bandwidth: {bandwidth_mbps:.2f} Mbps")
            # yield f"data: {json.dumps(data)}\n\n"

        # tell the client to stop sending viewport data
        print("data transmission finished")
        SEND_FINISHED = True
        # tell the client to stop sending viewport data
        socketio.start_background_task(target=send_splats_finished)

    # send the data in batches
    batch_num = 100 # total number of batches (+1)
    batch_size = gaussian_count // batch_num  # control the size of the batch
    
    return Response(generate_batches(batch_size, gaussian_count), content_type='text/event-stream')


@app.route('/api/load_scene_segmented', methods=['GET'])
def load_scene_segmented():
    print("load_scene_segmented triggered")
    global SENT_SPLATS, SCENE_POINTS, SCENE_OPACITIES, SCENE_COV3DS, SORTED_INDICES, SORTED_INDICES_CURR_POS, CURR_LAYER_SPLATS, LAYER_SIZE, CURR_LAYER_ID, LAYER_NUM, SEND_FINISHED, OBJECT_IDS, LAYER_IDS, CASE_ID
    CASE_ID = 1
    scene = request.args.get('scene', None)  # Get 'param1' value
    
    if not scene:
        return jsonify({"error": "Scene is not found present in the query parameter"}), 404
    
    # if segmentObjects, load the json file with object ids instead
    scene_file = f'{scene}_with_object_ids.json'

    try:
        with open(scene_file, 'r') as file: # change to the json file name that you want to load
            scene_data = json.load(file)
    except FileNotFoundError:
        return jsonify({"error": f"File {scene_file} not found"}), 404
    
    opacities = np.array(scene_data['opacities'])
    colors = np.array(scene_data['colors'])
    positions = np.array(scene_data['positions'])
    cov3ds = np.array(scene_data['cov3ds'])

    gaussian_count = scene_data['gaussian_count']
    # object ids of each splat, ranging from 0 - 255 
    object_ids = np.array(scene_data["object_ids"])
    layer_ids = np.array(scene_data["layer_id"])

    # The following code is debug only
    # gaussian_count = 20000
    # opacities = opacities[:gaussian_count]
    # colors = colors[:gaussian_count*3]
    # positions = positions[:gaussian_count*3]
    # cov3ds = cov3ds[:gaussian_count*6]
    # object_ids = object_ids[:gaussian_count]
    # layer_ids = layer_ids[:gaussian_count]


    # print("opacities.shape", opacities.shape)
    # print("colors.shape", colors.shape)
    # print("positions.shape", positions.shape)
    # print("cov3ds.shape", cov3ds.shape)    
    # print("object_ids.shape", object_ids.shape)
    # print("layer_ids.shape", layer_ids.shape)
    calculate_object_and_layer_id_to_splat_ids(object_ids, gaussian_count)
    # Make OBJECT_IDS and LAYER_IDS global so we can use it in get_layered_splat_ids
    
    OBJECT_IDS = object_ids.copy()
    LAYER_IDS = layer_ids.copy()
    print("Calculated object_and_layer_id_to_splat_ids.")
    if VISUALIZE_SEGMENTATION:
        colors = change_to_segmentation_color(colors, object_ids)

    SCENE_POINTS = positions.reshape(-1, 3).copy() 
    SCENE_COV3DS = cov3ds.reshape(-1, 6).copy()
    SCENE_OPACITIES = opacities.copy()
    SORTED_INDICES = []
    SORTED_INDICES_CURR_POS = 0
    SENT_SPLATS = set() # reset the sent splats if the server restarts
    # LAYER_SIZE = gaussian_count # For bicycle scene
    # CURR_LAYER_ID = 0 # Current layer id
    # NOTE: Making LAYER_NUM = 1 for now
    # LAYER_NUM = 1 # Number of layers
    # LAYER_NUM = gaussian_count//LAYER_SIZE # Number of layers
    # CURR_LAYER_SPLATS = set(range(0, (CURR_LAYER_ID+1)*LAYER_SIZE)) # does not include (CURR_LAYER_ID+1)*LAYER_SIZE)
    SEND_FINISHED = False

    def get_splats(opacities, colors, positions, cov3ds, batch_indices):
        
        """
        A helper function to get the splats batch from the batch_indices

        Args:
        
        positions (List[floats] : A flatten (originally 3x1 array) list of xyz of the Gaussian splats 
        colors (List[floats] : A flatten (originally 3x1 array) list of colors of the Gaussian splats 
        cov3ds (List[floats]): A flatten (originally 6x1 array) list of covariances of the Gaussian splats 
        opacities (List[floats]): A list of opacities of the Gaussian splats
        batch_indices (List[int]): The ids of the splats.

        Returns:
        The batched positions, colors, opacities, and cov3ds
        """
        if not batch_indices:
            return [], [], np.array([]), []
        opacities_batch = opacities[batch_indices].tolist()
        colors_batch = colors[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in batch_indices])].tolist()
        positions_batch = positions[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in batch_indices])]
        cov3ds_batch = cov3ds[np.concatenate([[6 * i, 6 * i + 1, 6 * i + 2, 6 * i + 3, 6 * i + 4, 6 * i + 5] for i in batch_indices])].tolist()
        return opacities_batch, colors_batch, positions_batch, cov3ds_batch
    
    def generate_batches(batch_size, gaussian_count):
        nonlocal opacities, colors, positions, cov3ds
        global scene_min, scene_max, is_first_path, VIEWMATRIX
        # Shared states with the socket
        global SORTED_INDICES, SORTED_INDICES_CURR_POS, SENT_SPLATS, CURR_LAYER_SPLATS, LAYER_SIZE, CURR_LAYER_ID, LAYER_NUM, SEND_FINISHED
        start_time = time.time()
        curr_size = 0 # size for the set of splats to be sent in the next second
        # with sort_lock:
        #     # Start with a random order if it's not already sorted
        #     # Since sorting has a chance of happening beforehand we need to also lock this!
        #     if not SORTED_INDICES:
        #         print("No ordering available, generating random ordering")
        #         SORTED_INDICES = rand_splats(CURR_LAYER_ID*LAYER_SIZE, (CURR_LAYER_ID+1)*LAYER_SIZE) # generate a random gaussian order
        #         # SORTED_INDICES = rand_splats(0, gaussian_count) # generate a random gaussian order

        # send_indices = get_layered_splat_ids() # current batch to send back 
        send_indices = []
        period_len = 1  # time limit for each batch 
                
        # Keep sending as long as there's splats left
        while len(send_indices)>0 or len(SENT_SPLATS) != gaussian_count:
            start_time = time.time()
            send_indices = get_layered_splat_ids()
            print("len(send_indices):", len(send_indices))

            curr_size =  len(send_indices)
            # curr_batch_size = math.ceil(curr_size / batch_num)
            print("Len of current send_indices:", curr_size)

            print(f"Starting time: {start_time}")
            print(f"len of send indices: {len(send_indices)}")

            # For each batch, we further split it into smaller batches 
            for i in range(0, curr_size, batch_size):
                print("Starting batch:", i)
                print("curr_size:", curr_size)
                # if time.time() - start_time >= period_len:
                #     print("1 second passed. Skipping remaining splats.")
                #     break
                
                batch_indices = send_indices[i:min(curr_size, i + batch_size)]
                opacities_batch = opacities[batch_indices].tolist()
                colors_batch = colors[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in batch_indices])].tolist()
                positions_batch = positions[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in batch_indices])]
                cov3ds_batch = cov3ds[np.concatenate([[6 * i, 6 * i + 1, 6 * i + 2, 6 * i + 3, 6 * i + 4, 6 * i + 5] for i in batch_indices])].tolist()

                SENT_SPLATS.update(batch_indices)
                for position in positions_batch:
                    scene_min = np.minimum(scene_min, position)
                    scene_max = np.maximum(scene_max, position)
                scene_min_batch = scene_min.tolist()
                scene_max_batch = scene_max.tolist()

                positions_batch = positions_batch.tolist()
                # count = end_index - start_index
                count = len(batch_indices)

                data = {
                    # 'is_path': False,
                    'gaussians': {
                        'colors': colors_batch,
                        'cov3Ds': cov3ds_batch,
                        'opacities': opacities_batch,
                        'positions': positions_batch,
                        'count': count,
                        'sceneMin': scene_min_batch,
                        'sceneMax': scene_max_batch,
                        'total_gs_num': gaussian_count
                    }
                }

                json_data = json.dumps(data)
                sse_message = f"data: {json_data}\n\n"
                # total_size = len(sse_message.encode('utf-8'))  # Calculate the size in bytes
            
                # curr_size += total_size
                
                # first send a start time back to the user
                time_data = json.dumps({
                    "type" : "timestamps",
                    # "timestamps" : time.time()
                })
                time_message = f"data: {time_data}\n\n"
                yield time_message
                # sse_start_time = time.time()
                yield sse_message # yield sse_message in does not wait for the client to fully receive or process the data before continuing.
                
                # elapsed_time = time.time() - sse_start_time
                # if elapsed_time > 0:
                #     bandwidth_bps = (len(sse_message.encode('utf-8')) * 8) / elapsed_time  # Bandwidth in bits per second
                #     bandwidth_mbps = bandwidth_bps / (1024*1024)  # Convert to Mbps
                #     print(f"Upload bandwidth: {bandwidth_mbps:.2f} Mbps")
                
            # Get the next batch, repeat until we have no more splats left
            # send_indices = get_layered_splat_ids()

        # tell the client to stop sending viewport data
        print("data transmission finished")
        SEND_FINISHED = True
        # tell the client to stop sending viewport data
        socketio.start_background_task(target=send_splats_finished)

    # send the data in batches
    batch_num = 100 # total number of batches (+1)
    batch_size = gaussian_count // batch_num # control the size of the batch
    
    return Response(generate_batches(batch_size, gaussian_count), content_type='text/event-stream')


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

class SortEarlyAbortionError(Exception):
    def __init__(self, message="Sorting was aborted"):
        super().__init__(message)

def compute_utility_values(points, cov3ds, opacities, sent_splats):
    
    """
    Compute the utility values given the points, VIEWMATRIX, etc
    
    Args:

        points (List[floats] : A flatten (originally 3x1 array) list of xyz of the Gaussian splats 
        cov3ds (List[floats]): A flatten (originally 6x1 array) list of covariances of the Gaussian splats 
        opacities (List[floats]): A list of opacities of the Gaussian splats
        sent_splats (Set[int]): A set of the ids of the sent splats.
        
    Returns (List[Tuple(float, int)]): A list of tuple, where utilities[i][0] is the utility value
                                       of the ith splat given the user's current viewport, and utilities[i][1] == i
              
    """
    print("Calculating utility values...")
    utilities_and_indexes = []
    # predicted_VIEWMATRIX = VIEWMATRIX
    predicted_VIEWMATRIX = viewport_predictor.predict()
    
    full_proj_transform = np.matmul(np.expand_dims(predicted_VIEWMATRIX, 0), np.expand_dims(PROJMATRIX, 0)).squeeze(0)
    campos = np.linalg.inv(predicted_VIEWMATRIX)[3, :3]
    for i, (point, cov3D, alpha) in enumerate(zip(points, cov3ds, opacities)):
        # if WAITING_THREADS > 1: 
        #     raise SortEarlyAbortionError("Sorting is aborted.")
        if i in sent_splats or (CASE_ID==3 and i not in CURR_LAYER_SPLATS):
            # set_counter+=1
            continue
        
        # frustum culling
        p_view = transformPoint4x3(point, predicted_VIEWMATRIX.flatten())
    #     if (p_view[2] <= 0.2):
    #         continue
        
        p_hom = transformPoint4x4(point, full_proj_transform.flatten())
        p_w = 1.0 / (p_hom[3]+ 0.0000001)
        p_proj = [p_hom[0] * p_w, p_hom[1] * p_w, p_hom[2] * p_w]
        point_image = [ndc2Pix(p_proj[0], IMAGE_WIDTH), ndc2Pix(p_proj[1], IMAGE_HEIGHT)]
        
        # 2D point inside viewport
    #     if (point_image[0] < 0 or point_image[0] > IMAGE_WIDTH or 
    #         point_image[1] < 0 or point_image[1] > IMAGE_HEIGHT):
    #         continue
        
        # Compute 2D screen-space covariance matrix
        cov = computeCov2D(point, FOCAL_X, FOCAL_Y, TANFOVX, TANFOVY, cov3D, predicted_VIEWMATRIX)

        # Invert covariance (EWA algorithm)
        det = (cov[0] * cov[2] - cov[1] * cov[1])
    #     if (det == 0.0):
    #         continue
            
        # det_inv = 1.0 / det
        # conic = { cov[2] * det_inv, -cov[1] * det_inv, cov[0] * det_inv }
        mid = 0.5 * (cov[0] + cov[2])
        lambda1 = mid + math.sqrt(max(0.1, mid * mid - det))
        lambda2 = mid - math.sqrt(max(0.1, mid * mid - det))
        # ax1 = math.sqrt(abs(lambda1))
        # ax2 = math.sqrt(abs(lambda2))
        
        # using a circle to approximate the area of a ellipse
        # lambda1 and lambda2 is the real 2 axes of the ellipse
        # use 3*standard deviation to cover 99.7% of the area
        my_radius = math.ceil(3.0 * math.sqrt(max(lambda1, lambda2))) # radius
        
        # omit pi
        # ellipse_area = abs(ax1)*abs(ax2)
        # circle_area = my_radius*my_radius
        
        # overlap with viewport
        overlap = calculate_overlap_area(IMAGE_WIDTH, IMAGE_HEIGHT, point_image, my_radius)
        
        distance = euclidean_distance(p_view, campos)
        # p = {
        #     'idx': i,
        #     'view':{'x': p_view[0], 'y': p_view[1], 'z': p_view[2]},
        #     'uv': {'x': point_image[0], 'y': point_image[1]},
        #     'axe1': ax1,
        #     'axe2': ax2,
        #     'radii': my_radius,
        #     'ellipse': ellipse_area,
        #     # 'circle': circle_area,
        #     'closeness': 1/distance,
        #     'opacity': alpha[0],
        #     'overlap': overlap,
        #     # 'utility': overlap*1/distance,
        #     'util_op': overlap*1/distance*alpha[0]  #our utility function
        # }
        # print("overlap", overlap)
        # print("distance", distance)
        # print("alpha", alpha)
        util_value = overlap*1/distance*alpha
        utilities_and_indexes.append((util_value, i))
    
    # get utility for all splats
    # utility = [p['util_op'] for p in splats]
    print("Utility values calculated successfully.", len(utilities_and_indexes))
    return utilities_and_indexes

# GPU based utility calculation is implemented below
def transformPoint4x4_batch(points, matrix4):
    # points: (N, 3)
    N = points.shape[0]
    ones = torch.ones((N, 1), dtype=points.dtype, device=points.device)
    points_h = torch.cat([points, ones], dim=1)  # (N, 4)
    matrix4 = matrix4.view(4, 4)  # (4, 4)
    transformed = torch.matmul(points_h, matrix4.T)  # (N, 4)
    return transformed
def transformPoint4x3_batch(points, matrix4):
    # points: (N, 3)
    N = points.shape[0]
    ones = torch.ones((N, 1), dtype=points.dtype, device=points.device)
    points_h = torch.cat([points, ones], dim=1)  # (N, 4)
    matrix4 = matrix4.view(4, 4)  # (4, 4)
    transformed = torch.matmul(points_h, matrix4.T)[:, :3]  # (N, 3)
    return transformed

def computeCov2D_batch(p_orig, cov3D, VIEWMATRIX, FOCAL_X, FOCAL_Y, tan_fovx, tan_fovy):
    # p_orig: (N, 3), cov3D: (N, 6)
    t = transformPoint4x3_batch(p_orig, VIEWMATRIX.flatten())  # (N, 3)
    z = t[:, 2]
    limx = 1.3 * tan_fovx
    limy = 1.3 * tan_fovy

    txtz = t[:, 0] / z
    tytz = t[:, 1] / z
    t[:, 0] = torch.clamp(txtz, -limx, limx) * z
    t[:, 1] = torch.clamp(tytz, -limy, limy) * z

    fx = FOCAL_X
    fy = FOCAL_Y
    J = torch.zeros((p_orig.shape[0], 3, 3), dtype=p_orig.dtype, device=p_orig.device)
    J[:, 0, 0] = fx / z
    J[:, 1, 1] = fy / z
    J[:, 0, 2] = -fx * t[:, 0] / z ** 2
    J[:, 1, 2] = -fy * t[:, 1] / z ** 2

    Vrk = torch.stack([
        torch.stack([cov3D[:, 0], cov3D[:, 1], cov3D[:, 2]], dim=1),
        torch.stack([cov3D[:, 1], cov3D[:, 3], cov3D[:, 4]], dim=1),
        torch.stack([cov3D[:, 2], cov3D[:, 4], cov3D[:, 5]], dim=1)
    ], dim=1)  # (N, 3, 3)

    # T = torch.matmul(VIEWMATRIX[:3, :3].to(p_orig.device), J)  # (3, 3) x (N, 3, 3)
    V = VIEWMATRIX[:3, :3].to(p_orig.device)  # (3, 3)
    V_batch = V.unsqueeze(0).expand(J.shape[0], -1, -1)  # (N, 3, 3)
    T = torch.matmul(V_batch, J)  # (N, 3, 3)

    # T = T.transpose(0, 1).transpose(1, 2)  # (N, 3, 3)
    
    # print("T shape:", T.shape)  # should be (N, 3, 3)
    # print("Vrk shape:", Vrk.shape)  # should be (N, 3, 3)
    # print("Vrk.T shape:", Vrk.transpose(1, 2).shape)
    # print("torch.matmul(Vrk.T, T) shape:", torch.matmul(Vrk.transpose(1, 2), T).shape)
    # print("T.T shape:", T.transpose(1, 2).shape)

    cov = torch.matmul(T.transpose(1, 2), torch.matmul(Vrk.transpose(1, 2), T))  # (N, 3, 3)

    # Apply low-pass filter
    cov[:, 0, 0] += 0.3
    cov[:, 1, 1] += 0.3

    return cov[:, 0, 0], cov[:, 0, 1], cov[:, 1, 1]  # Return elements for ellipse area

def compute_utility_values_torch(points, cov3ds, opacities, sent_splats):
    # GPU based utility computation
    print("Calculating utility values (GPU)...")

    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print("Using device:", torch.cuda.get_device_name(device) if device.type == 'cuda' else 'CPU')

    # Convert to tensors
    points = torch.tensor(points, dtype=torch.float32, device=device)
    cov3ds = torch.tensor(cov3ds, dtype=torch.float32, device=device)
    opacities = torch.tensor(opacities, dtype=torch.float32, device=device)

    N = points.shape[0]
    valid_mask = torch.ones(N, dtype=torch.bool, device=device)

    if sent_splats:
        sent_ids = torch.tensor(list(sent_splats), device=device)
        valid_mask[sent_ids] = False

    if CASE_ID == 3:
        curr_ids = torch.tensor(list(CURR_LAYER_SPLATS), device=device)
        layer_mask = torch.zeros(N, dtype=torch.bool, device=device)
        layer_mask[curr_ids] = True
        valid_mask &= layer_mask

    points = points[valid_mask]
    cov3ds = cov3ds[valid_mask]
    opacities = opacities[valid_mask]
    indices = torch.arange(N, device=device)[valid_mask]

    # Compute matrices
    # predicted_VIEWMATRIX = VIEWMATRIX.to(device)
    # PROJMATRIX_torch = PROJMATRIX.to(device)
    # predicted_VIEWMATRIX = torch.from_numpy(VIEWMATRIX.copy()).float().to(device)
    predicted_VIEWMATRIX = torch.from_numpy(viewport_predictor.predict().copy()).float().to(device) # with vp prediction
    PROJMATRIX_torch = torch.from_numpy(PROJMATRIX.copy()).float().to(device)


    full_proj_transform = torch.matmul(predicted_VIEWMATRIX, PROJMATRIX_torch)
    campos = torch.inverse(predicted_VIEWMATRIX)[3, :3]

    p_view = transformPoint4x3_batch(points, predicted_VIEWMATRIX.flatten())
    p_hom = transformPoint4x4_batch(points, full_proj_transform.flatten())

    p_w = 1.0 / (p_hom[:, 3] + 1e-7)
    p_proj = p_hom[:, :3] * p_w.unsqueeze(1)

    point_image = torch.stack([
        ((p_proj[:, 0] + 1.0) * IMAGE_WIDTH - 1.0) * 0.5,
        ((p_proj[:, 1] + 1.0) * IMAGE_HEIGHT - 1.0) * 0.5
    ], dim=1)

    c0, c1, c2 = computeCov2D_batch(points, cov3ds, predicted_VIEWMATRIX, FOCAL_X, FOCAL_Y, TANFOVX, TANFOVY)

    det = c0 * c2 - c1 * c1
    mid = 0.5 * (c0 + c2)
    lambda1 = mid + torch.sqrt(torch.clamp(mid * mid - det, min=0.1))
    lambda2 = mid - torch.sqrt(torch.clamp(mid * mid - det, min=0.1))
    radii = torch.ceil(3.0 * torch.sqrt(torch.max(lambda1, lambda2)))

    # Approximate overlap area (box clipped to screen bounds)
    # half_w = IMAGE_WIDTH / 2
    # half_h = IMAGE_HEIGHT / 2
    x_min = point_image[:, 0] - radii
    x_max = point_image[:, 0] + radii
    y_min = point_image[:, 1] - radii
    y_max = point_image[:, 1] + radii

    overlap_x1 = torch.clamp(x_min, 0, IMAGE_WIDTH)
    overlap_x2 = torch.clamp(x_max, 0, IMAGE_WIDTH)
    overlap_y1 = torch.clamp(y_min, 0, IMAGE_HEIGHT)
    overlap_y2 = torch.clamp(y_max, 0, IMAGE_HEIGHT)

    width = (overlap_x2 - overlap_x1).clamp(min=0)
    height = (overlap_y2 - overlap_y1).clamp(min=0)
    overlap_area = width * height

    distances = torch.norm(p_view - campos, dim=1)
    utility = overlap_area * opacities / distances

    utilities_and_indexes = list(zip(utility.tolist(), indices.tolist()))
    print("Utility values calculated successfully.", len(utilities_and_indexes))
    return utilities_and_indexes


def get_splats_indexes(points, cov3ds, opacities, sent_splats):
    """
    Sort the utilities but only get the indexes
    
    Args:
        positions (List[floats] : A flatten (originally 3x1 array) list of xyz of the Gaussian splats 
        colors (List[floats] : A flatten (originally 3x1 array) list of colors of the Gaussian splats 
        cov3ds (List[floats]): A flatten (originally 6x1 array) list of covariances of the Gaussian splats 
        sent_splats (Set[int]): A set of the ids of the sent splats.
        
    Returns:
        list: An index of all the splats, sorted based on the utility values in descending order

    """
    # print("Sorting splats...")
    start_time = time.time()
    # utilities_and_indexes = compute_utility_values(points, cov3ds, opacities, sent_splats)
    if torch.cuda.is_available():
        utilities_and_indexes = compute_utility_values_torch(points, cov3ds, opacities, sent_splats)
    else:
        utilities_and_indexes = compute_utility_values(points, cov3ds, opacities, sent_splats)
    start_sort_time = time.time()
    # Descending order
    utilities_and_indexes.sort(key=lambda x : -x[0])

    # only get the indexes
    sorted_indices = [x[1] for x in utilities_and_indexes]
    # print(f"Length of sorted indices: {len(sorted_indices)}")
    print(f"Took {time.time() - start_time}s to calculate and sort!")
    print(f"Took {start_sort_time - start_time}s to calculate!")
    return sorted_indices

"""
A socket that updates the download bandwidth
"""
@socketio.on('update_download_bandwidth')
def update_download_bandwidth(speedMbps):
    """
    data: speed in mbps 
    """    
    # TODO: not using this one
    if not speedMbps:
        print("speedMbps is missing in update_download_bandwidth")
        return
    # bandwidth_predictor.add_bandwidth(float(speedMbps))



"""
A socket that updates the viewport info and etc
"""
@socketio.on('update_viewport')
def update_viewport(data):
    # print("Receives new data...", data)
    # NOTE: We can probably hardcode everything except VIEWMATRIX to save some bandwidth
    global VIEWMATRIX, PROJMATRIX, IMAGE_WIDTH, IMAGE_HEIGHT, FOCAL_X, FOCAL_Y, TANFOVX, TANFOVY, PING, \
            SORTED_INDICES, SORTED_INDICES_CURR_POS, SENT_SPLATS, WAITING_THREADS, CURR_LAYER_SPLATS, \
                SEND_FINISHED, CASE_ID, BATCH_ID_ACK, SPLAT_SIZE, TARGET_BATCH_ID_ACK, BATCH_SIZE

    if SEND_FINISHED:
        return
    
    if CASE_ID == 0:
        return
    
    if CASE_ID != 1 and CASE_ID != 0:
        with WAITING_THREADS_lock:
            if WAITING_THREADS >= 1:
                print("Previous sorting haven't finished yet")
                return
            else:
                WAITING_THREADS += 1
                print("Start new sorting")

    # print("New data received", data)
    # update if provided, else leave it as it is
    if not data["viewmatrix"] or not data["focal_x"]:
        return 
    
    if "viewmatrix" in data:
        VIEWMATRIX = np.frombuffer(data["viewmatrix"], dtype=np.float32).reshape((4, 4)) 
        viewport_predictor.update(VIEWMATRIX)

    if "projmatrix" in data:
        PROJMATRIX = np.frombuffer(data["projmatrix"], dtype=np.float32).reshape((4, 4)) 
    # Convert other data to float
    IMAGE_WIDTH = float(data.get("image_width", IMAGE_WIDTH))
    IMAGE_HEIGHT = float(data.get("image_height", IMAGE_HEIGHT))
    FOCAL_X = float(data.get("focal_x", FOCAL_X))
    FOCAL_Y = float(data.get("focal_y", FOCAL_Y))
    TANFOVX = float(data.get("tanfovx", TANFOVX))
    TANFOVY = float(data.get("tanfovy", TANFOVY))
    # bw = 0
    # BW_timestep = time.time()*1000.0
    # bw = float(data.get("bandwidth", bw))
    # BW_timestep = float(data.get("BW_timestep", BW_timestep))/1000.0
    # print("BW at time: ", BW_timestep, " is: ", BW_timestep)
    # print("VIEWMATRIX: ", VIEWMATRIX)
    # print("PROJMATRIX: ", PROJMATRIX)
    # print("IMAGE_WIDTH: ", IMAGE_WIDTH)
    # print("IMAGE_HEIGHT: ", IMAGE_HEIGHT)
    # print("FOCAL_X: ", FOCAL_X)
    # print("FOCAL_Y: ", FOCAL_Y)
    # print("TANFOVX: ", TANFOVX)
    # print("TANFOVY: ", TANFOVY)
    # NOTE: It seems that only the viewmatrix will change when the user is moving
    
    # WAITING_THREADS += 1
    # Sorting is not needed for case 1 
    if CASE_ID == 1 or CASE_ID == 0:
        return

    
    with sort_lock:
        try:
            if SCENE_POINTS is None or SCENE_COV3DS is None or SCENE_OPACITIES is None:
                print("Scene is not fully loaded yet, aborting sorting...")
                return 
            print("Recomputing utility score")
            budget_in_mbps = bandwidth_predictor.get_predicted_bandwidth()
            batch_budget = BATCH_ID_ACK + budget_in_mbps*1024*1024/(SPLAT_SIZE*8*BATCH_SIZE)
            TARGET_BATCH_ID_ACK = BATCH_ID_ACK + int(batch_budget)

            if use_file_chunking:
                SORTED_INDICES = file_chunker.get_utility_values_and_splat_ids_from_viewmatrix(VIEWMATRIX)[1]
            else:
                SORTED_INDICES = get_splats_indexes(SCENE_POINTS, SCENE_COV3DS, SCENE_OPACITIES, SENT_SPLATS)
            # The pointer reset to 0 after sorting 
            SORTED_INDICES_CURR_POS = 0
        except SortEarlyAbortionError as e :
            print("Another data came in during sorting, aborting previous sorting...", e)
        except Exception as e:
            print("Unexpected error happened during sorting...", e)
        finally:
            with WAITING_THREADS_lock:
                WAITING_THREADS -= 1 
            print("Sorting task completed.")
            
            
"""
A socket that updates the bandwidth
"""
@socketio.on('update_bandwidth')
def update_bandwidth(data):
    # print("Receives new data...", data)
    # NOTE: We can probably hardcode everything except VIEWMATRIX to save some bandwidth
    global SEND_FINISHED, CASE_ID, BATCH_ID_ACK

    # if SEND_FINISHED or CASE_ID!=1:
    if SEND_FINISHED:
        return

    # print("New data received", data)
    # update if provided, else leave it as it is
    if not data["bandwidth"] or not data["BW_timestep"]:
        return 
    
    # Convert other data to float
    bw = 0 # in megabits per second
    BW_timestep = time.time()*1000.0
    bw = float(data.get("bandwidth", bw))
    BW_timestep = float(data.get("BW_timestep", BW_timestep))/1000.0
    BATCH_ID_ACK = int(data.get("BW_batch_id_ack", BATCH_ID_ACK))
    print("BW at time: ", BW_timestep, " is: ", bw, "Mbps", ", received batch id ack of ", BATCH_ID_ACK)
    bandwidth_predictor.add_bw_trace(bw, BW_timestep)
    # print("Predicted bw: ", bandwidth_predictor.get_predicted_bandwidth())


@app.route('/api/load_scene_sorted', methods=['GET'])
def load_scene_sorted():
    print("load_scene_sorted triggered")
    global SCENE_POINTS, SCENE_COV3DS, SCENE_OPACITIES, CASE_ID, SEND_FINISHED
    CASE_ID = 0
    SEND_FINISHED = False
    # DEFAULT_SCENE = "bicycle_sort_brightness.json"
    # DEFAULT_SCENE = "bicycle_sort_opacity.json"
    # DEFAULT_SCENE = "bicycle_sort_scale.json"
    # DEFAULT_SCENE = "bicycle_sort_sig.json"
    DEFAULT_SCENE = "bicycle_180k_sort_sig.json"
    # DEFAULT_SCENE = "bicycle_180k_org_opacity.json"
    try:
        with open(DEFAULT_SCENE, 'r') as file: # change to the json file name that you want to load
            scene_data = json.load(file)
    except FileNotFoundError:
        return jsonify({"error": "File DEFAULT_SCENE not found"}), 404
    
    opacities = np.array(scene_data['opacities'])
    colors = np.array(scene_data['colors'])
    positions = np.array(scene_data['positions'])
    cov3ds = np.array(scene_data['cov3ds'])
    gaussian_count = scene_data['gaussian_count']
    # indexes = scene_data["id"]
    # layer_indexes = scene_data["layer_id"]

    SCENE_POINTS = positions.reshape(-1, 3).copy() 
    SCENE_COV3DS = cov3ds.reshape(-1, 6).copy()
    SCENE_OPACITIES = opacities.copy()

    print("Finished reading data")
    sent_splats = set() 
        
    def generate_batches(batch_size, gaussian_count):
        global scene_min, scene_max, is_first_path, SEND_FINISHED
        
        # org_indices = rand_splats(0, gaussian_count)
        org_indices = list(range(0, gaussian_count))
        # period_len = 30 
        num_batch_sec = 1 
        # start_time = time.time()
        
        curr_pos=0
        # curr_bw=0 # current bandwidth
        send_indices = org_indices[curr_pos:curr_pos+batch_size*num_batch_sec]
        # for batch_index in range(num_batches):
        while len(send_indices)>0:
            # send_indices = org_indices[curr_pos:curr_pos+batch_size*num_batch_sec]
            # start_time = time.time()
            curr_size = 0 # data size sent in the current time window, used to estimate the upload bandwidth 
            # print(f"Starting time: {start_time}")
            print(f"len of send indices: {len(send_indices)}")
            for i in range(0, len(send_indices), batch_size):
                print(f"Start batch: {curr_pos//batch_size}")
                # if time.time() - start_time >= period_len:
                #     print("1 second passed. Skipping remaining splats.")
                #     break
                
                # Form the current batch
                batch_indices = send_indices[i:i + batch_size]
                opacities_batch = opacities[batch_indices].tolist()
                # colors_batch = colors[3 * np.array(batch_indices)].tolist()
                colors_batch = colors[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in batch_indices])].tolist()
                # positions_batch = positions[3 * np.array(batch_indices)]
                positions_batch = positions[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in batch_indices])]
                # cov3ds_batch = cov3ds[6 * np.array(batch_indices)].tolist()
                cov3ds_batch = cov3ds[np.concatenate([[6 * i, 6 * i + 1, 6 * i + 2, 6 * i + 3, 6 * i + 4, 6 * i + 5] for i in batch_indices])].tolist()
                
                # Mark these indices as sent
                sent_splats.update(batch_indices)

                # update scene_max and scene_min
                for position in positions_batch:
                    scene_min = np.minimum(scene_min, position)
                    scene_max = np.maximum(scene_max, position)
                scene_min_batch = scene_min.tolist()
                scene_max_batch = scene_max.tolist()

                positions_batch = positions_batch.tolist()
                # count = end_index - start_index
                count = len(batch_indices)

                data = {
                    # 'is_path': False,
                    'gaussians': {
                        'colors': colors_batch,
                        'cov3Ds': cov3ds_batch,
                        'opacities': opacities_batch,
                        'positions': positions_batch,
                        'count': count,
                        'sceneMin': scene_min_batch,
                        'sceneMax': scene_max_batch,
                        'total_gs_num': gaussian_count
                    }
                }
                # add delay to the server
                # delay = 1 # delay = original delay/batch_num
                # time.sleep(delay)
                
                # calculate the size of the batch data
                # Serialize to JSON
                json_data = json.dumps(data)

                # Calculate the size of the full SSE message
                sse_message = f"data: {json_data}\n\n"
                # total_size = len(sse_message.encode('utf-8'))  # Calculate the size in bytes
                # print(f"Batch {batch_index + 1}/{num_batches}: Total message size = {total_size} bytes")
                # all_batch_size+=total_size
                # print(f"current total size: {all_batch_size} bytes")
                # curr_size += total_size
                
                time_data = json.dumps({
                    "type" : "timestamps",
                    # "timestamps" : time.time()
                })
                time_message = f"data: {time_data}\n\n"
                yield time_message
                yield sse_message
                # yield f"data: {json.dumps(data)}\n\n"
                # delay = 1 # delay = original delay/batch_num
                # time.sleep(delay)
            # curr_bw = curr_size/(time.time() - start_time) # calculate the extimated bandwidth, might be incorrect as yield is non-blocking
            # print("curr_bw: ",curr_bw)
            curr_pos += batch_size*num_batch_sec
            send_indices = org_indices[curr_pos:curr_pos + batch_size*num_batch_sec]
            print(f"len of next send indices: {len(send_indices)}")
        SEND_FINISHED = True

    # send the data in batches
    batch_num = 100 # total number of batches (+1)
    batch_size = gaussian_count // batch_num  # control the size of the batch
    return Response(generate_batches(batch_size, gaussian_count), content_type='text/event-stream')


@app.route('/api/load_scene_load_all', methods=['GET'])
def load_scene_load_all():
    print("load_scene_load_all triggered")
    global SCENE_POINTS, SCENE_COV3DS, SCENE_OPACITIES, scene_min, scene_max
    try:
        with open(DEFAULT_SCENE, 'r') as file: # change to the json file name that you want to load
            scene_data = json.load(file)
    except FileNotFoundError:
        return jsonify({"error": "File DEFAULT_SCENE not found"}), 404
    
    opacities = np.array(scene_data['opacities']).tolist()
    colors = np.array(scene_data['colors'])
    positions = np.array(scene_data['positions'])
    cov3ds = np.array(scene_data['cov3ds'])
    gaussian_count = scene_data['gaussian_count']

    SCENE_POINTS = positions.reshape(-1, 3).copy() 
    SCENE_COV3DS = cov3ds.reshape(-1, 6).copy()
    SCENE_OPACITIES = opacities.copy()

    colors = colors[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in range(gaussian_count)])].tolist()
    positions = positions[np.concatenate([[3 * i, 3 * i + 1, 3 * i + 2] for i in range(gaussian_count)])].tolist()
    cov3ds = cov3ds[np.concatenate([[6 * i, 6 * i + 1, 6 * i + 2, 6 * i + 3, 6 * i + 4, 6 * i + 5] for i in range(gaussian_count)])].tolist()
    
    for position in positions:
        scene_min = np.minimum(scene_min, position)
        scene_max = np.maximum(scene_max, position)
    scene_min = scene_min.tolist()
    scene_max = scene_max.tolist()

    data = {
        # 'is_path': False,
        'gaussians': {
            'colors': colors,
            'cov3Ds': cov3ds,
            'opacities': opacities,
            'positions': positions,
            'count': gaussian_count,
            'sceneMin': scene_min,
            'sceneMax': scene_max,
            'total_gs_num': gaussian_count
        }, 
    }
    
    json_data = json.dumps(data)

    def return_sse(json_data):

        # sse_message =  f"data: {json.dumps(data)}\n\n"
        sse_message = f"data: {json_data}\n\n"
        yield sse_message

    return Response(return_sse(json_data), content_type='text/event-stream')

if __name__ == '__main__':
    # Since no port argument is explicitly passed to app.run(), Flask uses its default port, which is 5000.
    app.run(debug=True)