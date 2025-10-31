import os 
import json 
import math 

dataset_name = "bicycle_reso_3" 
config = {} 
with open(f"{dataset_name}/config.json", "r") as f:
    config = json.load(f)


X_STEP_SIZE = (config["x_ranges"][-1] -  config["x_ranges"][0]) / (config["X_RESO"] - 1)
Y_STEP_SIZE = (config["y_ranges"][-1] -  config["y_ranges"][0]) / (config["Y_RESO"] - 1)
Z_STEP_SIZE = (config["z_ranges"][-1] -  config["z_ranges"][0]) / (config["Z_RESO"] - 1)
PITCH_STEP_SIZE = (config["pitch_ranges"][-1] -  config["pitch_ranges"][0]) / (config["PITCH_RESO"] - 1)
YAW_STEP_SIZE = (config["yaw_ranges"][-1] -  config["yaw_ranges"][0]) / (config["YAW_RESO"] - 1)
ROLL_STEP_SIZE = (config["roll_ranges"][-1] -  config["roll_ranges"][0]) / (config["ROLL_RESO"] - 1)


def angular_distance(x, y):
    """Return the smallest distance between two angles (in degrees)."""
    return min((x - y) % 360, (y - x) % 360)

def round_to_nearest(x, a, b):
    """
    Round x to a if it's closer to a, else b
    """

    return a if abs(x - a) < abs(x - b) else b


def round_to_nearest_angle(x, a, b):
    """
    Round x angle to a if it's closer to a, else b
    This takes angle's difference into account, so 
    for example 350 degree is closer to 0 instead of 330, 
    this will return 0 instead of 330
    """
    dist_a = angular_distance(x, a)
    dist_b = angular_distance(x, b)
    return a if dist_a <= dist_b else b

def get_x(x):

    if x <= config["x_ranges"][0]:
        return config["x_ranges"][0]
    if x >= config["x_ranges"][-1]: 
        return config["x_ranges"][-1]
    x_offset = x - config["x_ranges"][0]
    i = int(x_offset // X_STEP_SIZE)
    return round_to_nearest(x, config["x_ranges"][i], config["x_ranges"][i + 1]) 

def get_x_idx(x):

    if x <= config["x_ranges"][0]:
        return 0
    if x >= config["x_ranges"][-1]: 
        return len(config["x_ranges"]) - 1
    x_offset = x - config["x_ranges"][0]
    i = int(x_offset // X_STEP_SIZE)
    if round_to_nearest(x, config["x_ranges"][i], config["x_ranges"][i + 1]) == config["x_ranges"][i]:
        return i 
    return i + 1


def get_y(y):

    if y <= config["y_ranges"][0]:
        return config["y_ranges"][0]
    if y >= config["y_ranges"][-1]: 
        return config["y_ranges"][-1]
    y_offset = y - config["y_ranges"][0]
    i = int(y_offset // Y_STEP_SIZE)
    return round_to_nearest(y, config["y_ranges"][i], config["y_ranges"][i + 1]) 

def get_y_idx(y):

    if y <= config["y_ranges"][0]:
        return 0
    if y >= config["y_ranges"][-1]: 
        return len(config["y_ranges"]) - 1
    y_offset = y - config["y_ranges"][0]
    i = int(y_offset // Y_STEP_SIZE)
    if round_to_nearest(y, config["y_ranges"][i], config["y_ranges"][i + 1]) ==  config["y_ranges"][i]:
        return i 
    return i + 1


def get_z(z):

    if z <= config["z_ranges"][0]:
        return config["z_ranges"][0]
    if z >= config["z_ranges"][-1]: 
        return config["z_ranges"][-1]
    z_offset = z - config["z_ranges"][0]
    i = int(z_offset // Z_STEP_SIZE)
    return round_to_nearest(z, config["z_ranges"][i], config["z_ranges"][i + 1]) 

def get_z_idx(z):

    if z <= config["z_ranges"][0]:
        return 0
    if z >= config["z_ranges"][-1]: 
        return len(config["z_ranges"]) - 1
    z_offset = z - config["z_ranges"][0]
    i = int(z_offset // Z_STEP_SIZE)
    if round_to_nearest(z, config["z_ranges"][i], config["z_ranges"][i + 1]) ==  config["z_ranges"][i]:
        return i 
    return i + 1


def get_pitch(pitch):

    if pitch <= config["pitch_ranges"][0]:
        return config["pitch_ranges"][0]
    if pitch >= config["pitch_ranges"][-1]: 
        return config["pitch_ranges"][-1]
    pitch_offset = pitch - config["pitch_ranges"][0]
    i = int(pitch_offset // PITCH_STEP_SIZE)
    return round_to_nearest(pitch, config["pitch_ranges"][i], config["pitch_ranges"][i + 1]) 

def get_pitch_idx(pitch):
    if pitch <= config["pitch_ranges"][0]:
        return 0
    if pitch >= config["pitch_ranges"][-1]: 
        return len(config["pitch_ranges"]) - 1
    pitch_offset = pitch - config["pitch_ranges"][0]
    i = int(pitch_offset // PITCH_STEP_SIZE)
    if round_to_nearest(pitch, config["pitch_ranges"][i], config["pitch_ranges"][i + 1]) ==  config["pitch_ranges"][i]:
        return i 
    return i + 1

def get_yaw(yaw):
    """
    Since yaw goes a full circle, we need to use round_to_nearest_angle instead of round_to_nearest
    """

    yaw %= 360 # just in case 

    if yaw <= config["yaw_ranges"][0]:
        return config["yaw_ranges"][0]
    if yaw >= config["yaw_ranges"][-1]: 
        return config["yaw_ranges"][-1]
    yaw_offset = yaw - config["yaw_ranges"][0]
    i = int(yaw_offset // YAW_STEP_SIZE)
    return round_to_nearest_angle(yaw, config["yaw_ranges"][i], config["yaw_ranges"][i + 1]) 

def get_yaw_idx(yaw):
    """
    Since yaw goes a full circle, we need to use round_to_nearest_angle instead of round_to_nearest
    """

    yaw %= 360 # just in case 

    if yaw <= config["yaw_ranges"][0]:
        return  0
    if yaw >= config["yaw_ranges"][-1]: 
        return len(config["yaw_ranges"]) - 1
    yaw_offset = yaw - config["yaw_ranges"][0]
    i = int(yaw_offset // YAW_STEP_SIZE)
    if round_to_nearest_angle(yaw, config["yaw_ranges"][i], config["yaw_ranges"][i + 1]) == config["yaw_ranges"][i]:
        return i 
    return i + 1


def get_roll(roll):

    if roll <= config["roll_ranges"][0]:
        return config["roll_ranges"][0]
    if roll >= config["roll_ranges"][-1]: 
        return config["roll_ranges"][-1]
    roll_offset = roll - config["roll_ranges"][0]
    i = int(roll_offset // ROLL_STEP_SIZE)
    return round_to_nearest(roll, config["roll_ranges"][i], config["roll_ranges"][i + 1]) 

def get_roll_idx(roll):

    if roll <= config["roll_ranges"][0]:
        return 0
    if roll >= config["roll_ranges"][-1]: 
        return len(config["roll_ranges"]) - 1
    roll_offset = roll - config["roll_ranges"][0]
    i = int(roll_offset // ROLL_STEP_SIZE)
    if round_to_nearest(roll, config["roll_ranges"][i], config["roll_ranges"][i + 1]) ==  config["roll_ranges"][i]:
        return i 
    return i + 1

def get_file_name(x, y, z, pitch, yaw):
    x_i = get_x_idx(x)
    y_i = get_y_idx(y)
    z_i = get_z_idx(z)
    pitch_i = get_pitch_idx(pitch)
    yaw_i = get_yaw_idx(yaw)
    filename = f"{x_i}{y_i}{z_i}{pitch_i}{yaw_i}.txt"
    return filename

def test_cases():
    assert get_x(-88.3) == config["x_ranges"][0]
    assert get_x(-17.3) == config["x_ranges"][0]
    assert get_x(-7.3) == config["x_ranges"][1]
    assert get_x(2.9) == config["x_ranges"][1]
    assert get_x(9.9) == config["x_ranges"][1]
    assert get_x(10.1) == config["x_ranges"][2]
    assert get_x(15.8) == config["x_ranges"][2]
    assert get_x(20.8) == config["x_ranges"][2]
    assert get_x(999.8) == config["x_ranges"][2]

    assert get_y(-999.3) == config["y_ranges"][0]
    assert get_y(-20) == config["y_ranges"][0]
    assert get_y(-20.0) == config["y_ranges"][0]
    assert get_y(-15.73182) == config["y_ranges"][0]
    assert get_y(-5) == config["y_ranges"][1]
    assert get_y(2.222) == config["y_ranges"][1]
    assert get_y(-0) == config["y_ranges"][1]
    assert get_y(-0.0) == config["y_ranges"][1]
    assert get_y(9.5) == config["y_ranges"][1]
    assert get_y(10.3) == config["y_ranges"][2]
    assert get_y(11.8) == config["y_ranges"][2]
    assert get_y(21.3) == config["y_ranges"][2]
    assert get_y(91231.8) == config["y_ranges"][2]

    assert get_z(-88.3) == config["z_ranges"][0]
    assert get_z(-17.3) == config["z_ranges"][0]
    assert get_z(-7.3) == config["z_ranges"][1]
    assert get_z(2.9) == config["z_ranges"][1]
    assert get_z(9.9) == config["z_ranges"][1]
    assert get_z(10.1) == config["z_ranges"][2]
    assert get_z(15.8) == config["z_ranges"][2]
    assert get_z(20) == config["z_ranges"][2]
    assert get_z(20.000000) == config["z_ranges"][2]
    assert get_z(20.8) == config["z_ranges"][2]
    assert get_z(999.8) == config["z_ranges"][2]

    assert get_pitch(0) == config["pitch_ranges"][0]
    assert get_pitch(0.1111111) == config["pitch_ranges"][0]
    assert get_pitch(0.2) == config["pitch_ranges"][0]
    assert get_pitch(1.2) == config["pitch_ranges"][0]
    assert get_pitch(27.3) == config["pitch_ranges"][0]
    assert get_pitch(35) == config["pitch_ranges"][0]
    assert get_pitch(44.33232) == config["pitch_ranges"][0]
    assert get_pitch(65.41231231) == config["pitch_ranges"][1]
    assert get_pitch(123.123) == config["pitch_ranges"][1]
    assert get_pitch(124.999) == config["pitch_ranges"][1]
    assert get_pitch(125.999) == config["pitch_ranges"][2]
    assert get_pitch(135.999) == config["pitch_ranges"][2]
    assert get_pitch(180) == config["pitch_ranges"][2]
    assert get_pitch(180.0) == config["pitch_ranges"][2]
    assert get_pitch(159.123131231) == config["pitch_ranges"][2]
    assert get_pitch(145.454545) == config["pitch_ranges"][2]

    assert get_yaw(361) == config["yaw_ranges"][0]
    assert get_yaw(0) == config["yaw_ranges"][0]
    assert get_yaw(19.99) == config["yaw_ranges"][0]
    assert get_yaw(21.00001212) == config["yaw_ranges"][0]
    assert get_yaw(99.999) == config["yaw_ranges"][0]
    assert get_yaw(360) == config["yaw_ranges"][0]
    assert get_yaw(90) == config["yaw_ranges"][0]
    assert get_yaw(101.999) == config["yaw_ranges"][1]
    assert get_yaw(122) == config["yaw_ranges"][1]
    assert get_yaw(138) == config["yaw_ranges"][1]
    assert get_yaw(180) == config["yaw_ranges"][1]
    assert get_yaw(218) == config["yaw_ranges"][1]
    assert get_yaw(259) == config["yaw_ranges"][1]
    assert get_yaw(261) == config["yaw_ranges"][2]
    assert get_yaw(270) == config["yaw_ranges"][2]
    assert get_yaw(300) == config["yaw_ranges"][2]
    assert get_yaw(359) == config["yaw_ranges"][2]

    assert get_roll(0) == config["roll_ranges"][0]
    assert get_roll(17.3) == config["roll_ranges"][0]
    assert get_roll(35.3) == config["roll_ranges"][0]
    assert get_roll(45.4) == config["roll_ranges"][0]
    assert get_roll(65.41231231) == config["roll_ranges"][1]
    assert get_roll(123.123) == config["roll_ranges"][1]
    assert get_roll(124.999) == config["roll_ranges"][1]
    assert get_roll(125.999) == config["roll_ranges"][2]
    assert get_roll(135.999) == config["roll_ranges"][2]
    assert get_roll(180) == config["roll_ranges"][2]
    assert get_roll(180.0) == config["roll_ranges"][2]
    assert get_roll(159.123131231) == config["roll_ranges"][2]
    assert get_roll(145.454545) == config["roll_ranges"][2]
    
    assert get_file_name(-20, -20, -20, 0, 0) == "00000.txt"
    assert get_file_name(0, 0, 0, 0, 0) == "11100.txt"
    assert get_file_name(0, 0, 0, 161, 359) == "11122.txt"
    assert get_file_name(42.213, 0, -12321, 122, 360.3) == "21010.txt"
    print("all test cases passed.")

test_cases() 