generate_viewport_utility_files.py generates permutations of x,y,z,pitch,yaw,roll, compute its viewmatrix,
calculate the respective utility values, and sort it. Lastly, it saves it to a .json file so it can be 
postprocess later (e.g. turn into multiple chunks of files).

To increase the resolution, change x, y, z, pitch, yaw, roll to a higher number.

To change the scene, change SCENE_FILENAME to some other scenes

# How does the file-chunking method work?
First we need to know the SCENE_MIN and SCENE_MAX: For example, the following is for the bicycle scene

SCENE_MIN = np.array([-20, -20, -20])
SCENE_MAX = np.array([20, 20, 20])

For pitch (up and down), yaw (left and right), and roll (tilt left and right), the 
min and maxes are respectively 0° - 180°, 0° - 360°, and 0° - 180°. 

If we define the resolutions like so: 

X_RESO = 3 
Y_RESO = 3
Z_RESO = 3
PITCH_RESO = 3
YAW_RESO = 3
ROLL_RESO = 3

Then, the ranges will be splitted into 
x : [-20.   0.  20.]
y : [-20.   0.  20.]
z : [-20.   0.  20.]
pitch : [  0.  90. 180.]
yaw : [  0. 180. 360.]
roll : [  0.  90. 180.]

Obviously, the higher the resolutions the better the accuracy, but the storage requirements will 
also increase exponentially. 

After running generate_viewport_utility_files.py, we will have obtained 
X_RESO * Y_RESO * Z_RESO * PITCH_RESO * YAW_RESO * ROLL_RESO files, where each file
is named after the convetion 
{x_index}{y_index}{z_index}{pitch_index}{yaw_index}.txt
where the indexes are 0 - 2 in this case. 

Note that roll_index is not included. In each of the .txt file, there will be 2*ROLL_RESO number of 
lines - for example, if ROLL_RESO = 3, the first 2 lines is the utility values list and splat_id list
corresponding to the roll of 0 degree - the next 2 lines corresponds to 90 degree, and the last 2 lines
corresponds to 180 degree. 

To be more clear, 00000.txt will contain the utility values and splat_id lists (sorted) for the viewport
information with x = -20, y = -20, z = -20, pitch = 0, yaw = 0. If row degree is 0, we need to grab the first
2 lines in 00000.txt.

Whereas 21102.txt will contain the utility values and splat_id lists (sorted) for the viewport
information with x = 20, y = 0, z = 0, pitch = 0, yaw = 360. If row is 180, then we need to grab
the last 2 lines in 21102.txt

## During demo
We first initialize a class (to be defined) that grabs the config file from the respective directory
The config file will contain the x, y, z, pitch, yaw, and roll ranges that was used to compute the 
file chunks. For the example above, the config file will contain 
x : [-20.   0.  20.]
y : [-20.   0.  20.]
z : [-20.   0.  20.]
pitch : [  0.  90. 180.]
yaw : [  0. 180. 360.]
roll : [  0.  90. 180.]

With this, we can compute the nearest neighbor of a viewport in O(1) time. 

During the demo, when we retrieve a user's viewmatrix, we get it in this form

[ 1-2(qy2+qz2)  2(qxqy-qzqw)  2(qxqz+qyqw) px
  2(qxqy+qzqw)  1-2(qx2+qz2)  2(qyqz-qxqw) py
  2(qxqz-qyqw)  2(qyqz+qxqw)  1-2(qx2+qy2) pz
  0             0             0            1  ]


We can obtain the x, y, z by simply retrieving px, py, and pz. 

We can obtain the pitch, yaw, roll like so 

function quatToEuler(q) {
  const [x, y, z, w] = q;
  const pitch = Math.asin(2 * (w * x - y * z));
  const yaw = Math.atan2(2 * (w * y + x * z), 1 - 2 * (x * x + y * y));
  const roll = Math.atan2(2 * (w * z + x * y), 1 - 2 * (x * x + z * z));
  return [pitch, yaw, roll]; // in radians
}

Once we obtain these 6 parameters, we map each parameters to its closest neighbor 
using the values we retrieved from the config file earlier. 

For example, given the following parameters 
x = -3.7 -> 0 
y = -11.3 -> -20
z = 99.2 -> 20
pitch = 27.3 -> 0
yaw = 188.3 -> 180
row = 173.2 -> 180

Once we obtain these 6 parameters, we can compute the exact index to where the file lies.
For this specified example, the file will be 10201.txt, since row is 180, we need to grab 
the 5th and 6th lines.