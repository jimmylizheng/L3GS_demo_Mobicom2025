# Demo: L3GS: Layered 3D Gaussian Splats for Efficient 3D Scene Delivery

This is the git repo for the implementation of the Mobicom 2025's Demo: L3GS: Layered 3D Gaussian Splats for Efficient 3D Scene Delivery. This is a mobile implementation based on our main conference paper [L3GS: Layered 3D Gaussian Splats for Efficient 3D Scene Delivery](https://arxiv.org/pdf/2504.05517). The technical details and implementations are different from the main conference paper but the key algorithms are the same. The implementation is based on the previous [3D Gaussian Splatting Web Viewer](https://github.com/kishimisu/Gaussian-Splatting-WebGL). Javascript and WebGL2 are used for the implementation of a 3D gaussian rasterizer based on the paper [3D Gaussian Splatting
for Real-Time Radiance Field Rendering](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/).

## Quick Start

Clone the project to your local machine.

Download the `.ply` file containing the Gaussian splats using the following command and put it at the root directory of the project (you can use wget <URL_TO_PLY_FILE>).

Use processData.py to convert the .ply file into a .json file: "python3 processData.py" (need to change the utility functions and output directory following the comments in the code).

Run the command "python3 app.py" in your CLI to launch the server (need to change the directory of the generated .json file and server parameters following the comments in the code).

Run the command "python3 -m http.server 8000" in your CLI to launch the client.

Access the client rendering result through "http://localhost:8000/"

Follow the GUI's instruction to navigate around the scene.

## Evaluation Guide

This section is not related to the Demo's evaluation. Some useful scripts are provided in case the users want to do the evaluation by themselves.

To collect user traces, click "Start Logging" to start logging the path. Click "Save Path" to save the logged path.

Click "Load Path" to load the recorded path.

Click "Start Replay" to replay the loaded path with scalable loading and the program will automatically take screenshots for evaluation.

Run "python3 evaluation.py" to compute the evaluation result. Follow the comments in evaluation.py to modify the data directories.

Run "python3 bar_plot.py" to plot the evaluation results. Change the corresponding values in the code based on the evaluation.py's output.

Run "python3 dist_plot.py" to plot the cdf of splat attributes.

## Implementation Details

In this implementation, each gaussian is processed by a vertex shader to create a screen-space bounding rectangle made of 4 vertices, which is then colorized using a fragment shader.

#### Scale, Rotation, 3D covariance

In the original implementation, the scale and rotation attributes for each gaussian are sent to the GPU in order to calculate its 3D covariance matrix, which is ultimately used to compute its screen-space bouding rectangle. This allow to dynamically resize the splats for visualization purposes.

In this implementation, the 3D covariance is pre-computed as a one-time operation to avoid recomputing it at each frame, and also avoid sending the scale and rotation attributes to the GPU.
The splat size parameter is used differently to still allow to dynamically resize the splats

#### Harmonics

The gaussians don't have a "color" attribute, instead their color is encoded using 16 spherical harmonics (that are vectors of 3 components). This allow for a more realistic view-dependant lighting, however it needs 48 floats per gaussian which is huge for scenes that typically have millions of gaussians.
Fortunately, not all of the harmonics coefficients are necessary to compute the final color, using more will only increase the accuracy. Here are the different degrees we can use:

- Degree 3: 16 harmonics (48 floats) per gaussian
- Degree 2: 9 harmonics (27 floats) per gaussian
- Degree 1: 4 harmonics (12 floats) per gaussian
- Degree 0: 1 harmonic (3 floats) per gaussian [no view-dependant lighting]

All degrees above 0 are view-dependant and the color for each gaussian needs to be recomputed each time the view matrix is updated.
Using degree 0 for this implementation is clearly the best in term of performances as it avoid sending any spherical harmonic to the GPU, and allow to pre-compute the gaussian color as a one-time operation before rendering.
The visual impact is clearly negligible compared to the performance gain.

## Code Structure

- **processData.py**: Processes a .ply file to generate a structured .json file for scheduler.
- **app.py**: Flask backend that serves the rendered scene and handles communication between the client
  and server.
- **dist_plot.py**: Plot cdf for different splat attributes.
- **evaluation.py**: Evaluation script that calculate average SSIM, average PSNR and QoE for multiple directories.
- **evaluation_cmp.py**: Evaluation script that calculate average SSIM and average PSNR for two directories.
- **bar_plot.py**: Produce bar plots to visualize the result.

src/

- **main.js**: Setup the main thread and do the rendering.
- **load_worker.js**: Worker thread script that receives data stream from the server and send it to the main thread for rendering.
- **loader.js**: Load and pre-process a .ply file containing gaussian data (not used by SGD).
- **worker-sort.js**: Web Worker that sorts gaussian splats by depth.
- **camera.js**: Camera manager.
- **utils.js**: WebGL & utilities.
- **gui.js**: Setup GUI.
- **gizmo.js**: gizmo render code.

shaders/

- **splat_vertex.glsl**: vertex shader that processes 4 vertices per gaussian to compute its 2d bounding quad

- **splat_fragment.glsl**: fragment shader that processes and colorize all pixels for each gaussian

## Bandwidth control/simulation

To simulate the bandwidth, we use toxiproxy.
The scripts needed for running toxiproxy is under the directory named toxiproxy.
To install toxiproxy:

(Mac) brew install toxiproxy

(Linux/WSL) see https://github.com/Shopify/toxiproxy for details.

**Ubuntu**

```bash
$ wget -O toxiproxy-2.1.4.deb https://github.com/Shopify/toxiproxy/releases/download/v2.1.4/toxiproxy_2.1.4_amd64.deb
$ sudo dpkg -i toxiproxy-2.1.4.deb
$ sudo service toxiproxy start
```

(Windows) You can download the release from https://github.com/Shopify/toxiproxy/releases. A release for Windows is also available under the toxiproxy directory.

For Windows users, use sh scripts ending with _win instead for the following setup.

Once downloaded, you can run the script **start_toxiproxy_sever.sh** in the root directory to start the toxiproxy server the toxiproxy directory

Then, on a **separate terminal**, run the **setup_toxiproxy_100mbps.sh** script to set the bandwidth to 100mbps. You can also manually change the value in the script if you would like to test a different bandwidth.

If you want to kill the proxy, run **delete_toxiproxy.sh**

Now, in the code, you have to make request to port 5100 instead of port 5000.

Explanation:
Toxiproxy create a "proxy" that directs requests from a port to another port, this is how they
are able to simulate different bandwidth and latency. So for example, if you were initializing
SSE stream previously like so (frontend):

    const url = `http://127.0.0.1:5000/api/load_scene?scene=${encodeURIComponent(
      scene
    )}`;
    const eventSource = new EventSource(url);

You need to change the port to 5100:

    const url = `http://127.0.0.1:5100/api/load_scene?scene=${encodeURIComponent(
      scene
    )}`;
    const eventSource = new EventSource(url);

Feel free to manually change the port number in the shell scripts as well.

## Measure bandwidth with iperf3

To measure bandwidth with iperf3, first run the command `iperf3 -s -p <server_port>` where server_port is the
port number of your server (e.g 5000). This will setup a listener that listens for incoming test data.

Then, on another terminal, run `iperf3 -c 127.0.0.1 -p <client_port> -R` where client_port is the port
number of your client. E.g if you are using toxiproxy and you forward requests from
port 5100 (client_port) to port 5000 (server_port), then client_port will be 5100 in this case.

If you want to test upload speed, remove the -R flag and run `iperf3 -c 127.0.0.1 -p 5100`.

This test can be used in conjunction with toxiproxy to ensure that your scripts are setup properly.

## How to get Global Significance Score (v_list)
To obtain the v_list (global significance score) for a particular scene, you need to first follow the repository's README to init the conda environment. Then, you need to run run_prune_pt_finetune_scene1_sav e_sort.sh in the LightGaussian repository, change the parameters as needed (such as start_pointcloud to your own path).

You would need to specify 
-start_pointcloud: The .ply file you want to calculate the score for 
-s: The folder for the dataset, this folder can be found on dropbox (e.g the nerf360/bicycle folder in dropbox)
-m: The path you want to save the output files to

After running the script, there will be a v_list.pth that corresponds to the global significance score of the scene, then you can use that to sort the scene. Refer to processDataWithObjectId.py to see how to sort using global significance score, which requires the v_list.pth generated from the process above.

Some debugging tips: You might need to load a specific version of cuda and/or gcc in order for this to work.  

To see all available cuda or gcc on Greatlakes, type 
- module avail cuda 
or
- module avail gcc

When following the README to init the conda environment, be careful when installing some packages, as it might update existing packages to some other unintended version - e.g., updating a pytorch to a non-GPU version. I spent quite some time debugging so pay attention to that. 

## How to obtain the 16-dimensional Identity encoding obj_dc_0 - obj_dc_15 for a ply file

Given any ply file, we can generate the 16-dimensional Identity encoding vector (obj_dc_0 - obj_dc_15) for each splat using the GaussianGrouping library. This identity encoding is used in segmentating the splats.

### Training from scratch

If you already have the segmentation dataset with the gray masks, feel free to jump to the next step "Grouping splats". 

A segmentation dataset with gray mask is a folder that contains the folders distorted/, sparse/, images/, images_train/, sparse/, stereo/, and object_mask/.

For a raw dataset (e.g., the one in the Dropbox folder 3d_splat_share/nerf360/bicycle), you would have to train from scratch. Download the raw dataset provided on Dropbox, e.g., the 3d_splat_share/nerf360/bicycle folder, it contains the sparse/ folder, poses_bounds.npy, and the 5 images folder - images/, images_2/, images_4/, images_6/, and images_8/, images_8/ contains the images of the bicycle with the smallest resolutions, while images/ contains the highest resolutions. You need this 3d_splat_share/nerf360/bicycle to train the bicycle scene, likewise for other scenes.


First we need to generate the gray masks, here are the steps:
1. Get the dataset from Dropbox or other sources (e.g., Huggingfaces).
2. Activate the gaussian_grouping conda environment and 
3. In your dataset folder, rename images_8/ to input/. We are using images_8/ here because it has the lowest resolution, using a higher number like images_6/ will likely result in OOM, but feel free to give it a try as well.
4. Then, run python convert.py in the gaussian-grouping folder. This will convert the dataset to get it ready for the grey mask segmentation. 
5. Then, cd into the *gaussian-grouping/Tracking-Anything-with-DEVA/*
6. Run python demo/demo_automatic.py \
  --chunk_size 4 \
  --img_path <img_path> \
  --amp \
  --temporal_setting semionline \
  --size 480 \
  --output <output_path> \
  --use_short_id  \
  --suppress_small_objects  \
  --SAM_PRED_IOU_THRESHOLD 0.7

Change <img_path> to the images/ folder that you obtained after running convert.py. It would probably look something like this "../data/bicycle2/images". 

Replace <output_path> to whatever the output path you would like the resulting segmentation masks to be in, e.g., "path/to/output/bicycle". This is where an Annotations/ folder will be stored after the training, it contains the grey segmentation mask that is needed during the GaussianGrouping training.

3. Once the training is done (should take around ~5mins), you should have an Annotations folder that contains the gray masks for the images supplied in <img_path>. 

Then, run this 
cp -r <output_path>/Annotations path/to/dataset/object_mask

Where path/to/dataset is the path to the raw dataset you downloaded (the one with images/, images_2/, sparse/, etc). 

4. Now you have the object_mask in the original raw dataset, you are ready to start the GaussianGrouping training! 

You can also refer to: https://github.com/lkeab/gaussian-grouping/blob/main/docs/train.md

### Grouping splats

The GaussianGrouping training essentially gives each splat a 16-dimensional "Identity Encoding" (see page 3 of https://arxiv.org/pdf/2312.00732). This Identity Encoding can later be used by a simplistic Conv2d model to classify it into one of the 256 class to do segmentation.
 
Now, to train, simply run ./script/train.sh <dataset_name> 1 in the gaussian-grouping directory, where <dataset_name> is the name of the dataset you trained in the previous step, e.g., it would be bicycle if you trained a bicycle scene. The directory data/<dataset_name> should contain object_mask/, images/, sparse/, distorted/, etc. These folders are needed during training. If you ran the previous steps correctly (convert.py and cp the Annotations/ folder), then you should be good here. 

The training saves the .ply files and classifier weights at different intervals, such as iteration 1000, 3000, 7000, and 30000. The training gets slower and slower. The scene is also "densified", meaning more and more splats are added into the scene to make it look more realistic. To decrease the number of splats you would need to look into how to prune the splats. 

After the training is done, you can preprocess the .ply files with the obj_dc_0 - obj_dc_15 attributes with classify_object_ids/classifySplatsAndConvert.py to add the segmentation class to each splat. 

## Reference

- [Original paper](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/) (3D Gaussian Splatting
  for Real-Timef Radiance Field Rendering)

- [Webgl Splat Renderer by antimatter15](https://github.com/antimatter15/splat): clean and concise implementation with no external library from which are coming many optimizations related to sorting (web-worker, view matrix difference treshold, count sort)

- [3D Gaussian Splatting Web Viewer](https://github.com/kishimisu/Gaussian-Splatting-WebGL): Original code base that this project based on.

- [L3GS: Layered 3D Gaussian Splats for Efficient 3D Scene Delivery](https://arxiv.org/pdf/2504.05517): Main conference paper.

# Case 1 SplatSelector Integration

For Case 1, we need to send the optimal layered splats back to the user. 

1. For this, the .ply file used is required to have not just the object_ids, but also
the layer_ids. Run the processDataWithObjectId.py to get the .json file with object_ids,
layer_ids, and splat_ids.

2. Then, in the load_scene handler, we first need to compute a map object_and_layer_id_to_splats where 
(object_id, layer_id) tells us the list of splat ids that belongs to this object at this layer. 

3. Now, asynchronously, a socket event is established with the front-end, and the front-end will
send viewport information every second. Upon receiving the viewport information, this asynchronous
socket will calculate the utility score for each unsent splat (sent splats will be ignored). For each
utility value, its respective splat index is also included (as a tuple, e.g (utility_score, splat_id) -> (232.41, 16)).
Then, we initialize two 256x4 (256 objects, 4 layers) matrices, one for util and one for size,
we go through each of the splat index and update the two matrices. 

Once this is finished, we will have obtained the 256x4 size and util matrices. Then, we need to 
get the column-wise cumulative sum for both of the matrices by doing 
  util = np.cumsum(util, axis=1)
  size = np.cumsum(size, axis=1)
We will also need to obtain the budget by calling 
  budget = bandwidth_predictor.get_latest_predicted_bandwidth()
Then, we can call 
  ss = SplatSelector(util, size, budget)
  objects_to_download = ss.solve_multiple_choice_knapsack()
where objects_to_download is the 256x4 matrix and objects_to_download[i][j] = 1
indicates we need to download the ith object at jth layer.

objects_to_download will be made global so we can access it in the main thread again (load_scene)

4. Back in the main thread (load_scene), everytime we want to send a splat
Then, we need to go through the latest objects_to_download to figure out which splats we need to
put in the SENT_SPLATS set and which splats we need to send back to the user. This is where
the object_and_layer_id_to_splats map we constructed in step 2 will come in handy, we can 
obtain all the splat ids given the object id and layer id, update the SENT_SPLATS, and put this 
list of splats to the splats that we want to send back for this batch. Once we loop through all 256x4 
entries of objects_to_download, we will have obtained all the splats to send back for this second, then
we yield this data back to the user (in generate_batches). 

Lastly, we sleep for a second (time.sleep(1)) and repeat 4 while 3 runs in the background as long 
as the splats have not finsihed sending.

NOTE: Once a batch of splat is sent back, in the next iteration, the respective entries in the 
size matrix will be decreased, therefore the SplatSelector might select repeated objects in the 
subsequent iterations. This is fine as long as we keep track of all the sent_splats and not 
sending back repeating splats. 

For example, if in the first iteration the size matrix is 
[[1, 2, 3],
 [4, 5, 6]]
and the SplatSelector outputs 
[[1, 1, 0]
 [0, 0, 0]]

In the next iteration, size will be 
[[0, 0, 1],
 [4, 5, 6]]
and the SplatSelector will again think the first object 
should be downloaded and it might output something like 

[[1, 1, 1]
  ^  ^  <---- REPEATED! But this is fine, as long as we don't send it back twice!
 [1, 1, 0]]
