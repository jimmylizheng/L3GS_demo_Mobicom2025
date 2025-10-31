import os 
import json 
import math 
import numpy as np 
from scipy.spatial.transform import Rotation as R

class FileChunker:

    def __init__(self, dataset_name= "bicycle_reso_3"):
        self.dataset_name = dataset_name
        BASE_DIR = os.path.dirname(os.path.abspath(__file__))
        target_dir = os.path.join(BASE_DIR, self.dataset_name)
        if not os.path.isdir(target_dir):
            raise Exception(f"Directory {dataset_name} doesn't exist, \
                             please first generate the files using file_chunking/generate_viewport_utility_files.py!")
        self.prefix = "file_chunking"
        self._init_config()

        # change this to whatever your file prefix is 

    def _init_config(self):
        config_path = os.path.join(self.prefix, self.dataset_name, "config.json")
        with open(config_path, "r") as f:
            self.config = json.load(f)

        self.X_STEP_SIZE = (self.config["x_ranges"][-1] -  self.config["x_ranges"][0]) / (self.config["X_RESO"] - 1)
        self.Y_STEP_SIZE = (self.config["y_ranges"][-1] -  self.config["y_ranges"][0]) / (self.config["Y_RESO"] - 1)
        self.Z_STEP_SIZE = (self.config["z_ranges"][-1] -  self.config["z_ranges"][0]) / (self.config["Z_RESO"] - 1)
        self.PITCH_STEP_SIZE = (self.config["pitch_ranges"][-1] -  self.config["pitch_ranges"][0]) / (self.config["PITCH_RESO"] - 1)
        self.YAW_STEP_SIZE = (self.config["yaw_ranges"][-1] -  self.config["yaw_ranges"][0]) / (self.config["YAW_RESO"] - 1)
        self.ROLL_STEP_SIZE = (self.config["roll_ranges"][-1] -  self.config["roll_ranges"][0]) / (self.config["ROLL_RESO"] - 1)



    def _angular_distance(self, x, y):
        """Return the smallest distance between two angles (in degrees)."""
        return min((x - y) % 360, (y - x) % 360)

    def get_file_name(self, x, y, z, pitch, yaw):
        """
        Get the name of the filechunk given the x y z pitch and yaw
        """
        x_i = self.get_x_idx(x)
        y_i = self.get_y_idx(y)
        z_i = self.get_z_idx(z)
        pitch_i = self.get_pitch_idx(pitch)
        yaw_i = self.get_yaw_idx(yaw)
        filename = f"{x_i}{y_i}{z_i}{pitch_i}{yaw_i}.txt"
        return filename
    
    def get_utility_values_and_splat_ids(self, x, y, z, pitch, yaw, roll):
        """
        Get the utility values and splat ids
        """
        filename = self.get_file_name(x, y, z, pitch, yaw)
        roll_i = self.get_roll_idx(roll) * 2 # 0, 1, or 2
        filechunk_path = os.path.join(self.prefix, self.dataset_name, filename)
        with open(filechunk_path, "r") as f:
            lines = f.readlines()
        
        utility_values, splat_ids = eval(lines[roll_i].strip()), eval(lines[roll_i + 1].strip())
        return utility_values, splat_ids

    def _get_xyzpyr_from_view_matrix(self, view_matrix):

        view_matrix_np = np.array(view_matrix).transpose()
        x, y, z = view_matrix_np[0, -1], view_matrix_np[1, -1], view_matrix_np[2, -1]
        rotation_matrix = view_matrix_np[:3, :3]
        rotation = R.from_matrix(rotation_matrix)
        euler_angles = rotation.as_euler('xyz', degrees=True)  # Pitch, Yaw, Roll
        pitch, yaw, roll = euler_angles
        print("POSE INFO:", x, y, z, pitch, yaw, roll)

        return x, y, z, pitch, yaw, roll 
    
    def get_utility_values_and_splat_ids_from_viewmatrix(self, viewmatrix):
        """
        Get the utility values and splat ids
        """
        x, y, z, pitch, yaw, roll = self._get_xyzpyr_from_view_matrix(viewmatrix)
        return self.get_utility_values_and_splat_ids(x, y, z, pitch, yaw, roll)

    def round_to_nearest(self, x, a, b):
        """
        Round x to a if it's closer to a, else b
        """

        return a if abs(x - a) < abs(x - b) else b


    def round_to_nearest_angle(self, x, a, b):
        """
        Round x angle to a if it's closer to a, else b
        This takes angle's difference into account, so 
        for example 350 degree is closer to 0 instead of 330, 
        this will return 0 instead of 330
        """
        dist_a = self._angular_distance(x, a)
        dist_b = self._angular_distance(x, b)
        return a if dist_a <= dist_b else b

    def get_x(self, x):

        if x <= self.config["x_ranges"][0]:
            return self.config["x_ranges"][0]
        if x >= self.config["x_ranges"][-1]: 
            return self.config["x_ranges"][-1]
        x_offset = x - self.config["x_ranges"][0]
        i = int(x_offset // self.X_STEP_SIZE)
        return self.round_to_nearest(x, self.config["x_ranges"][i], self.config["x_ranges"][i + 1]) 

    def get_x_idx(self, x):

        if x <= self.config["x_ranges"][0]:
            return 0
        if x >= self.config["x_ranges"][-1]: 
            return len(self.config["x_ranges"]) - 1
        x_offset = x - self.config["x_ranges"][0]
        i = int(x_offset // self.X_STEP_SIZE)
        if self.round_to_nearest(x, self.config["x_ranges"][i], self.config["x_ranges"][i + 1]) == self.config["x_ranges"][i]:
            return i 
        return i + 1


    def get_y(self, y):

        if y <= self.config["y_ranges"][0]:
            return self.config["y_ranges"][0]
        if y >= self.config["y_ranges"][-1]: 
            return self.config["y_ranges"][-1]
        y_offset = y - self.config["y_ranges"][0]
        i = int(y_offset // self.Y_STEP_SIZE)
        return self.round_to_nearest(y, self.config["y_ranges"][i], self.config["y_ranges"][i + 1]) 

    def get_y_idx(self, y):

        if y <= self.config["y_ranges"][0]:
            return 0
        if y >= self.config["y_ranges"][-1]: 
            return len(self.config["y_ranges"]) - 1
        y_offset = y - self.config["y_ranges"][0]
        i = int(y_offset // self.Y_STEP_SIZE)
        if self.round_to_nearest(y, self.config["y_ranges"][i], self.config["y_ranges"][i + 1]) ==  self.config["y_ranges"][i]:
            return i 
        return i + 1


    def get_z(self, z):

        if z <= self.config["z_ranges"][0]:
            return self.config["z_ranges"][0]
        if z >= self.config["z_ranges"][-1]: 
            return self.config["z_ranges"][-1]
        z_offset = z - self.config["z_ranges"][0]
        i = int(z_offset // self.Z_STEP_SIZE)
        return self.round_to_nearest(z, self.config["z_ranges"][i], self.config["z_ranges"][i + 1]) 

    def get_z_idx(self, z):

        if z <= self.config["z_ranges"][0]:
            return 0
        if z >= self.config["z_ranges"][-1]: 
            return len(self.config["z_ranges"]) - 1
        z_offset = z - self.config["z_ranges"][0]
        i = int(z_offset // self.Z_STEP_SIZE)
        if self.round_to_nearest(z, self.config["z_ranges"][i], self.config["z_ranges"][i + 1]) ==  self.config["z_ranges"][i]:
            return i 
        return i + 1


    def get_pitch(self, pitch):

        if pitch <= self.config["pitch_ranges"][0]:
            return self.config["pitch_ranges"][0]
        if pitch >= self.config["pitch_ranges"][-1]: 
            return self.config["pitch_ranges"][-1]
        pitch_offset = pitch - self.config["pitch_ranges"][0]
        i = int(pitch_offset // self.PITCH_STEP_SIZE)
        return self.round_to_nearest(pitch, self.config["pitch_ranges"][i], self.config["pitch_ranges"][i + 1]) 

    def get_pitch_idx(self, pitch):
        if pitch <= self.config["pitch_ranges"][0]:
            return 0
        if pitch >= self.config["pitch_ranges"][-1]: 
            return len(self.config["pitch_ranges"]) - 1
        pitch_offset = pitch - self.config["pitch_ranges"][0]
        i = int(pitch_offset // self.PITCH_STEP_SIZE)
        if self.round_to_nearest(pitch, self.config["pitch_ranges"][i], self.config["pitch_ranges"][i + 1]) ==  self.config["pitch_ranges"][i]:
            return i 
        return i + 1

    def get_yaw(self, yaw):
        """
        Since yaw goes a full circle, we need to use self.round_to_nearest_angle instead of self.round_to_nearest
        """

        yaw %= 360 # just in case 

        if yaw <= self.config["yaw_ranges"][0]:
            return self.config["yaw_ranges"][0]
        if yaw >= self.config["yaw_ranges"][-1]: 
            return self.config["yaw_ranges"][-1]
        yaw_offset = yaw - self.config["yaw_ranges"][0]
        i = int(yaw_offset // self.YAW_STEP_SIZE)
        return self.round_to_nearest_angle(yaw, self.config["yaw_ranges"][i], self.config["yaw_ranges"][i + 1]) 

    def get_yaw_idx(self, yaw):
        """
        Since yaw goes a full circle, we need to use self.round_to_nearest_angle instead of self.round_to_nearest
        """

        yaw %= 360 # just in case 

        if yaw <= self.config["yaw_ranges"][0]:
            return  0
        if yaw >= self.config["yaw_ranges"][-1]: 
            return len(self.config["yaw_ranges"]) - 1
        yaw_offset = yaw - self.config["yaw_ranges"][0]
        i = int(yaw_offset // self.YAW_STEP_SIZE)
        if self.round_to_nearest_angle(yaw, self.config["yaw_ranges"][i], self.config["yaw_ranges"][i + 1]) == self.config["yaw_ranges"][i]:
            return i 
        return i + 1


    def get_roll(self, roll):

        if roll <= self.config["roll_ranges"][0]:
            return self.config["roll_ranges"][0]
        if roll >= self.config["roll_ranges"][-1]: 
            return self.config["roll_ranges"][-1]
        roll_offset = roll - self.config["roll_ranges"][0]
        i = int(roll_offset // self.ROLL_STEP_SIZE)
        return self.round_to_nearest(roll, self.config["roll_ranges"][i], self.config["roll_ranges"][i + 1]) 

    def get_roll_idx(self, roll):

        if roll <= self.config["roll_ranges"][0]:
            return 0
        if roll >= self.config["roll_ranges"][-1]: 
            return len(self.config["roll_ranges"]) - 1
        roll_offset = roll - self.config["roll_ranges"][0]
        i = int(roll_offset // self.ROLL_STEP_SIZE)
        if self.round_to_nearest(roll, self.config["roll_ranges"][i], self.config["roll_ranges"][i + 1]) ==  self.config["roll_ranges"][i]:
            return i 
        return i + 1
