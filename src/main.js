let gl, program;
let cam = null;
let worker = null;
let isWorkerSorting = false;
let canvasSize = [0, 0];

let renderFrameRequest = null;
let renderTimeout = null;
let bandwidthTracesTime = []; //
let bandwidthTracesMbps = []; // in kilobits per second
let latencyTracesTime = []; //
let latencyTracesMs = []; //


let gaussianCount;
let sceneMin, sceneMax;
let gizmoRenderer = new GizmoRenderer();
let positionBuffer, positionData, opacityData;
let allGaussiansCached = null;
let preload = false; 

let load_finish = false;
let recordViewpointInterval = null;
let startRecordingViewpoint = false;
let recordingTimestamps = "";
let RECORD_VIEWPOINT_FREQUENCY_MS = 1000;
let TOXIPROXY_PORT = 5100;
// NEEDED FOR UPDATING SOCKET DATA
let VIEWMATRIX = null;
let PROJMATRIX = null;
let IMAGE_WIDTH = null;
let IMAGE_HEIGHT = null;
let FOCAL_X = null;
let FOCAL_Y = null;
let TANFOVX = null;
let TANFOVY = null;
let SOCKET = null;
// let PING = 0;
let BW = 0; // bandwidth
let BW_timestep = Date.now();
let UPDATE_VIEWPORT_INTERVAL = null;
// const UPDATE_VIEWPORT_INTERVAL_MS = 1000;
const UPDATE_VIEWPORT_INTERVAL_MS = 50;

let allGaussians = {
  gaussians: {
    colors: [],
    cov3Ds: [],
    opacities: [],
    positions: [],
    count: 0,
  },
};

const settings = {
  scene: "bicycle",
  bandwidth_trace_type : "None", 
  segmentObjects : "No", 
  renderResolution: 0.2,
  maxGaussians: 1e6,
  scalingModifier: 1,
  sortingAlgorithm: "count sort",
  loadingMode: "Ours",
  onChangeSegmentObjects: (value) => {
    settings.segmentObjects = value;

    let segmentObjectsBool = value.toLowerCase() == "yes" ? true : false;
    if (segmentObjectsBool){
      settings.url = "http://127.0.0.1:5100/api/load_scene_segmented";
    } else {
      settings.url = "http://127.0.0.1:5100/api/load_scene";
    }

    cam.startPathReplay(false, allGaussiansCached);
  }, 
  onChangeLoadingMode: (value) => {
    preload = false;
    if (value.toLowerCase() == "ours"){
      console.log("Loading mode: ours")
      settings.url = "http://127.0.0.1:5100/api/load_scene";
    }
    else if (value.toLowerCase() == "sorted"){
      settings.url = "http://127.0.0.1:5100/api/load_scene_sorted";
    }
    else if (value.toLowerCase() == "preload"){
      if (!allGaussiansCached){
        console.error("The scene hasn't been preloaded yet.")
        return;
      }
      settings.url = "preload";
      preload = true;
    } 
    else if (value.toLowerCase() == "load all"){
      settings.url = "http://127.0.0.1:5100/api/load_scene_load_all";
    } 
     else{
      console.log("Loading mode not recognized")
    }

    init_viewport_socket();

    cam.startPathReplay(preload, allGaussiansCached);
  }, 
  bgColor: "#000000",
  speed: 0.07,
  fov: 47,
  debugDepth: false,
  freeFly: false,
  sortTime: "NaN",
  url : `http://127.0.0.1:5100/api/load_scene`,
  uploadFile: () => document.querySelector("#input").click(),

  // Camera calibration
  calibrateCamera: () => {},
  finishCalibration: () => {},
  showGizmo: true,

  // Camera path following
  startPathLogging: () => cam.startPathLogging(100), // Start logging with an interval of 100ms
  savePath: () => cam.saveLoggedPath(), // Save the logged path
  loadPath: () => {}, // Placeholder for loading
  startReplay: () => {
    init_viewport_socket();
    return cam.startPathReplay();
  }, // Start replaying the path
  pathDuration: 10, // Default path duration for replay

  // VR stuff
  enterVR: async () => await cam.startVRSession(),
  leaveVR: async () => await cam.stopVRSession(),
  startRecordingViewpoint: async () => {
    if (startRecordingViewpoint) return;
    startRecordingViewpoint = true;
    recordingTimestamps = new Date().toISOString();
    console.log("Recording viewpoint starts");
  },
  stopRecordingViewpoint: async () => {
    if (!startRecordingViewpoint) return;
    startRecordingViewpoint = false;

    if (recordViewpointInterval) {
      console.log("Cleared viewpoint itnerval");
      clearInterval(recordViewpointInterval);
      recordViewpointInterval = null;
    }
    console.log("Stopped Recording Viewpoint");
  },
  moveWithHead: () => {
    if (!cam) {
      console.error("Cam not initialized yet");
      return;
    }

    cam.moveWithHead = true;
    cam.disableController = true;
  },
  moveWithController: () => {
    if (!cam) {
      console.error("Cam not initialized yet");
      return;
    }

    cam.moveWithHead = false;
    cam.disableController = false;
  },
};

let prevScene = settings.scene;

// NOTE: TENTATIVE, FEEL FREE TO ADD MORE OR CHANGE TO ANOTHER FILE
const bandwidthTracesFilenames = {
  None : null, 
  High : "normalized_bw/lumos-throughput-high-31.txt", 
  Mid : "normalized_bw/lumos-throughput-mid-13.txt", 
  Low : "normalized_bw/lumos-throughput-low-47.txt",
}

const defaultCameraParameters = {
  bicycle: {
    up: [0, 0.886994, 0.461779],
    target: [-1, 0, 0],
    camera: [4.950796326794864, 1.7307963267948987, 2.5],
    defaultCameraMode: "freefly",
    size: "?mb",
  },
  room: {
    up: [0, 0.886994, 0.461779],
    target: [0, 0, 0],
    camera: [4.950796326794864, 1.7307963267948987, 2.5],
    defaultCameraMode: "freefly",
    size: "270mb",
  },
  building: {
    up: [0, 0.968912, 0.247403],
    target: [-0.262075, 0.76138, 1.27392],
    camera: [-1.1807959999999995, 1.8300000000000007, 3.99],
    defaultCameraMode: "orbit",
    size: "326mb",
  },
  garden: {
    up: [0.05554, 0.928368, 0.367486],
    target: [0.338164, 1.198655, 0.455374],
    defaultCameraMode: "orbit",
    size: "1.07gb [!]",
  },
};

// When capture is true, capture a screenshot
let capture = false;
// Keypress listener, press c to capture the screenshot
document.addEventListener("keydown", (event) => {
  // Check if the 'c' key is pressed
  if (event.key === "c" || event.key === "C") {
    console.log("C key pressed: Taking screenshot...");
    // takeScreenshot
    capture = true;
  }
});

async function initMeasureBandwidth() { 
  const url = "http://127.0.0.1:5100/api/bandwidth_test";
  // setInterval(async () => {
  //   try {
  //     const startTime = performance.now();
  //     const response = await fetch(url);
      
  //     const latency = response.headers.get('X-Latency-ms');
  //     console.log("latency:", latency)
  //     const blob = await response.blob();
  //     const endTime = performance.now();
  //     const fileSizeInBits = blob.size * 8;
  //     const timeInSeconds = (endTime - startTime - latency) / 1000;
  //     const speedMbps = fileSizeInBits / timeInSeconds / (1024 * 1024);;
  //     updateGraph(getCurrentTime(), speedMbps);
  //     SOCKET.emit("update_download_bandwidth", speedMbps);
  //   } catch (error) {
  //     console.error("Error measuring bandwidth:", error);
  //   }
  // }, 500);
  const TOXI_SOCKET = io.connect("http://127.0.0.1:5100"); 

  TOXI_SOCKET.on("connect", () => {
    console.log("Connected to Toxi server.");
    TOXI_SOCKET.emit("bandwidth_test"); 
  });
  
  let startTime = performance.now()
  TOXI_SOCKET.on("bandwidth_test", (response) => {
        
    // const endTime = Date.now() / 1000;
    endTime = performance.now();
    const latency = response.latency;
    const timeInSeconds = (endTime - startTime - latency) / 1000; // Convert to seconds
    const receivedData = response.data;  // 5MB 
    const fileSizeInBits = receivedData.byteLength * 8; 
    startTime = endTime;
    const speedMbps = fileSizeInBits / (1024 * 1024) / timeInSeconds;
    updateGraph(getCurrentTime(), speedMbps);
    SOCKET.emit("update_download_bandwidth", speedMbps);
    // console.log(`Download Speed: ${speedMbps.toFixed(2)} Mbps`);
  });
}

async function initMeasureLatency() {
  const url = "http://127.0.0.1:5100/api/latency";

  setInterval(async () => {
    try {
      const startTime = performance.now();
      await fetch(url);
      const endTime = performance.now();
      updateGraphLatency(getCurrentTime(), endTime - startTime);
    } catch (error) {
      console.error("Error measuring bandwidth:", error);
    }
  }, 1000);
}



// async function initMeasureBandwidth() {
//   const url = "http://127.0.0.1:5100/api/bandwidth_test";
//   let sentTime = null;
//   let receivedTime = null;

//   const eventSource = new EventSource(url);
//   eventSource.onmessage = async function (event) {
//     const responseData = JSON.parse(event.data);
//     console.log("responseData", responseData)
//     if (responseData.type == "timestamps") {
//       // sentTime = new Date(responseData.timestamps * 1000);
//       sentTime = performance.now();
//     } else {
      
//       receivedTime = performance.now();
//       const timeElapsed = ((receivedTime - sentTime) / 1000).toPrecision(
//         10
//       ); // in seconds
//       const dataSize = new TextEncoder().encode(event.data).length; // Size in bytes
//       let bandwidthBps = (dataSize * 8) / timeElapsed;
//       const bandwidthMbps = bandwidthBps / (1024 * 1024); // in megabits per second
//       updateGraph(getCurrentTime(), bandwidthMbps);
//     } 

//   }

// }

function getCachedSplats(scene_name) {
  return  localStorage.getItem(scene_name);

}

// Cache the splats if it's not already cached
function cacheSplats(scene_name, splats) {
  const cachedData = localStorage.getItem(scene_name);
  if (cachedData) return; 
  localStorage.setItem("scene_name", JSON.stringify(splats));
}
function init_viewport_socket() {
  // Send viewport, bandwidth, and latency data back to the server periodically
  console.log("Starting viewport socket...");
  UPDATE_VIEWPORT_INTERVAL = setInterval(async () => {
    viewportData = {
      viewmatrix: VIEWMATRIX,
      projmatrix: PROJMATRIX,
      image_width: IMAGE_WIDTH,
      image_height: IMAGE_HEIGHT,
      focal_x: FOCAL_X,
      focal_y: FOCAL_Y,
      tanfovx: TANFOVX,
      tanfovy: TANFOVY,
      // ping: PING,
      bandwidth: BW,
      BW_timestep: BW_timestep,
    };
    // console.log("Sending viewport data", viewportData);
    SOCKET.emit("update_viewport", viewportData);
  }, UPDATE_VIEWPORT_INTERVAL_MS);
}

function init_bw_socket() {
  // Send viewport, bandwidth, and latency data back to the server periodically
  console.log("Starting bandwidth socket...");
  UPDATE_BW_INTERVAL = setInterval(async () => {
    bandwidthData = {
      bandwidth: BW,
      BW_timestep: BW_timestep,
    };
    // console.log("Sending viewport data", viewportData);
    SOCKET.emit("update_bandwidth", bandwidthData);
  }, UPDATE_BW_INTERVAL_MS);
}

async function main() {
  console.log("Main starts");
  // Setup webgl context and buffers
  const { glContext, glProgram, buffers } = await setupWebglContext();
  gl = glContext;
  program = glProgram; // Handy global vars

  if (gl == null || program == null) {
    document.querySelector("#loading-text").style.color = `red`;
    document.querySelector(
      "#loading-text"
    ).textContent = `Could not initialize the WebGL context.`;
    throw new Error("Could not initialize WebGL");
  }

  // Setup web worker for multi-threaded sorting
  worker = new Worker("src/worker-sort.js");
  // Setup web worker for multi-threaded scene loading
  load_worker = new Worker("src/load_worker.js");

  // Event that receives sorted gaussian data from the worker
  worker.onmessage = (e) => {
    const { data, sortTime } = e.data;
    console.log("worker rcvd msg");
    console.log("data", data)

    if (sortTime == 0) {
      cam.disableMovement = false;
    }

    if (
      getComputedStyle(document.querySelector("#loading-container")).opacity !=
      0
    ) {
      document.querySelector("#loading-container").style.opacity = 0;
      cam.disableMovement = false;
    }

    const updateBuffer = (buffer, data) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
    };

    updateBuffer(buffers.color, data.colors);
    updateBuffer(buffers.center, data.positions);
    updateBuffer(buffers.opacity, data.opacities);
    updateBuffer(buffers.covA, data.cov3Da);
    updateBuffer(buffers.covB, data.cov3Db);
    console.log("Updated buffer")
    // Needed for the gizmo renderer
    positionBuffer = buffers.center;
    positionData = data.positions;
    opacityData = data.opacities;

    settings.sortTime = sortTime;

    isWorkerSorting = false;
    requestRender();
    setupGraph();
  };

  
  load_worker.onmessage = function (event) {
    // parse the received data for each batch
    const responseData = event.data;
    console.log("responseData", responseData)
    BW = responseData.bw_info.bandwidthMbps;
    // LATENCY = responseData.bw_info.latency;
    BW_timestep = responseData.bw_info.BW_timestep;
    BW_batch_id_ack = responseData.bw_info.batch_id_ack;
    bandwidthData = {
      bandwidth: BW,
      BW_timestep: BW_timestep,
      BW_batch_id_ack: BW_batch_id_ack,
    };
    // Sending bandwidth data to the backend. This is non-blocking
    SOCKET.emit("update_bandwidth", bandwidthData); // in megabits per second
    // console.log(`ending bandwidth data to the backend: ${BW.toFixed(2)} Mbps`);

    updateGraph(change_t_format(BW_timestep), BW);
    // updateGraphLatency(change_t_format(BW_timestep), LATENCY);
    if (!load_finish) {
      // append new data to current data
      allGaussians.gaussians.count += responseData.gaussians.count;
      allGaussians.gaussians.colors = allGaussians.gaussians.colors.concat(
        responseData.gaussians.colors
      );
      allGaussians.gaussians.cov3Ds = allGaussians.gaussians.cov3Ds.concat(
        responseData.gaussians.cov3Ds
      );
      allGaussians.gaussians.opacities =
        allGaussians.gaussians.opacities.concat(
          responseData.gaussians.opacities
        );
      allGaussians.gaussians.positions =
        allGaussians.gaussians.positions.concat(
          responseData.gaussians.positions
        );

      gaussianCount = allGaussians.gaussians.count; // ?? question here
      // **update sceneMin and sceneMax for each batch**
      sceneMin = responseData.gaussians.sceneMin;
      sceneMax = responseData.gaussians.sceneMax;

      // debug info
      console.log("Updated sceneMin:", sceneMin);
      console.log("Updated sceneMax:", sceneMax);

      // hide the loading icon when starting receving information
      if (
        getComputedStyle(document.querySelector("#loading-container"))
          .opacity != 0
      ) {
        document.querySelector("#loading-container").style.opacity = 0;
        cam.disableMovement = false;
      }

      // process the received 3DGS data
      console.log("allGaussiansallGaussians", allGaussians)
      worker.postMessage(allGaussians); // send the accumulated 3DGS data to Web Worker
      // const cameraParameters = scene ? defaultCameraParameters[scene] : {}
      // if (cam == null) cam = new Camera(cameraParameters)

      // else cam.setParameters(cameraParameters)
      cam.update();

      // Update GUI
      // settings.maxGaussians controls the max number of splats to be rendered
      if (settings.maxGaussians > gaussianCount) {
        settings.maxGaussians = Math.min(settings.maxGaussians, gaussianCount);
      } else {
        settings.maxGaussians = Math.max(settings.maxGaussians, gaussianCount);
      }
      maxGaussianController.max(gaussianCount);
      maxGaussianController.updateDisplay();
      cam.setNeedsWorkerUpdate();

      // close the event souorce
      if (responseData.gaussians.total_gs_num <= gaussianCount) {
        console.log("load finishes.", allGaussians);
        load_finish = true;
        if (!allGaussiansCached) {
          allGaussiansCached = JSON.parse(JSON.stringify(allGaussians));

        }
        // console.log("cam.disableMovement: ",cam.disableMovement);
        // // capture the screenshot
      }
    }
  };

  // Setup GUI

  initGUI();

  // Setup gizmo renderer
  await gizmoRenderer.init();

  // Load the default scene (for real application)
  //   console.log("settings.scene", typeof settings.scene);
  await loadScene({ scene: settings.scene, url: settings.url });

  // Load the default scene and do the path replay at the same time (for measurement)
  // const loadScenePromise = loadScene({ scene: settings.scene });
  // const LoadandReplayPromise = loadandReplayPath();
  // await Promise.all([loadScenePromise, LoadandReplayPromise]);

  console.log("main ends");

  // Connect to socket

  // Emit update_viewport every second
  // Needs to be called after Start Replay
  SOCKET = io.connect("http://127.0.0.1:5000"); // Connect to Flask SocketIO server

  init_viewport_socket();

  SOCKET.on("splats_sent_finished", (data) => {
    console.log("Clearing update viewport interval:", data);
    clearInterval(UPDATE_VIEWPORT_INTERVAL);
  });

  // initMeasureBandwidth();
  // initMeasureLatency();
}


// Load a .ply scene specified as a name (URL fetch) or local file
async function loadScene({ scene, file,  url = null, preload = false, allGaussiansCached = null}) {
  gl.clearColor(0, 0, 0, 0);
  gl.clear(gl.COLOR_BUFFER_BIT);
  if (!preload) {
    if (cam) cam.disableMovement = true;
    document.querySelector("#loading-container").style.opacity = 1;
  }

  sceneMin = new Array(3).fill(Infinity);
  sceneMax = new Array(3).fill(-Infinity);

  // Create a StreamableReader from a URL Response object
  if (scene != null) {
    console.log(scene);
    scene = scene.split("(")[0].trim();
    console.log(scene);
    // preprocess the scene name and send it to the load_worker

    // load_worker.postMessage({scene, file});
    try {
      console.log("start to wait for worker loading");

      const cameraParameters = scene ? defaultCameraParameters[scene] : {};
      if (cam == null) cam = new Camera(cameraParameters);
      // reset position when loading a different scene 
      if (prevScene != scene) {

        cam.target = [...cameraParameters.target]
        cam.target = [...cameraParameters.up]
        if (cameraParameters.camera){

          cam.theta = cameraParameters.camera[0] ?? -Math.PI / 2;
          cam.phi = cameraParameters.camera[1] ?? Math.PI / 2;
          cam.radius = cameraParameters.camera[2] ?? 3;
        }
        prevScene = scene;

      }

      allGaussians.gaussians.count = 0;
      allGaussians.gaussians.colors = [];
      allGaussians.gaussians.cov3Ds = [];
      allGaussians.gaussians.opacities = [];
      allGaussians.gaussians.positions = [];
      if (preload){
        console.log("Preloading...")
        // worker.postMessage(allGaussians);
        // need to close the previous connection 
        // worker.postMessage(allGaussians);
        gizmoRenderer.render();
        console.log("clear the previous data and reload the scene");
        load_finish = false;
        load_worker.postMessage({ scene, file, newUrl : url, allGaussiansCached: allGaussiansCached });

        // const preloadEvent = new MessageEvent("message", { data: allGaussians });
        // load_worker.onmessage(preloadEvent);
      } else{

        worker.postMessage(allGaussians);
        gizmoRenderer.render();
        console.log("clear the previous data and reload the scene");
        load_finish = false;
        load_worker.postMessage({ scene, file, newUrl : url });
      }

      // start replaying when the client is receiving the data
      // cam.startPathReplay();
    } catch (error) {
      console.error("Error loading scene in main.js:", error);
      return;
    }
  } else if (file != null) {
    contentLength = file.size;
    reader = file.stream().getReader();
    settings.scene = "custom";
  } else {
    throw new Error("No scene or file specified");
  }
}

function requestRender(...params) {
  if (renderFrameRequest != null) cancelAnimationFrame(renderFrameRequest);

  renderFrameRequest = requestAnimationFrame(() => render(...params));
}

function computeFOVFromProjection(projMatrix) {
  // Extract the FOV from the projection matrix
  // const tan_fovy = 1 / projMatrix[5]; // projMatrix[1][1]
  // const tan_fovx = 1 / projMatrix[0]; // projMatrix[1][1]
  // const aspectRatio = projMatrix[5] / projMatrix[0]; // projMatrix[1][1] / projMatrix[0][0]
  // const tan_fovx = tan_fovy * aspectRatio;

  const fov_x = 2 * Math.atan(1 / projMatrix[0]); // element [0] is 1 / tan(fov_x/2)
  const fov_y = 2 * Math.atan(1 / projMatrix[5]); // element [5] is 1 / tan(fov_y/2)
  const tan_fovx = Math.tan(fov_x / 2);
  const tan_fovy = Math.tan(fov_y / 2);
  // const tan_fovx = (tan_fovy * cam.W) / cam.H;

  // Calculate focal lengths
  const focal_y = cam.H / (2 * tan_fovy);
  const focal_x = cam.W / (2 * tan_fovx);

  // console.log(
  //   "tan_fovx: ",
  //   tan_fovx,
  //   "tan_fovy: ",
  //   tan_fovy,
  //   "focal_y: ",
  //   focal_y,
  //   "focal_x: ",
  //   focal_x
  // );
  return { tan_fovy, tan_fovx, focal_y, focal_x };
}

// Render a frame on the canvas
function render(width, height, res) {
  // Update canvas size
  const resolution = res ?? settings.renderResolution;
  const canvasWidth = width ?? Math.round(canvasSize[0] * resolution);
  const canvasHeight = height ?? Math.round(canvasSize[1] * resolution);

  if (gl.canvas.width != canvasWidth || gl.canvas.height != canvasHeight) {
    gl.canvas.width = canvasWidth;
    gl.canvas.height = canvasHeight;
  }

  // Setup viewport
  if (!cam || !cam.xrSession) {
    gl.viewport(0, 0, gl.canvas.width, gl.canvas.height);
    // gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
  }
  gl.useProgram(program);

  // Update camera path-following and position (for path following function)
  // cam.updatePathFollow();
  // logCurrentPosition();
  cam.updatePathReplay();
  // Update camera
  cam.update();

  // Original implementation parameters
  // const W = gl.canvas.width;
  // const H = gl.canvas.height;
  let W = gl.canvas.width;
  let H = gl.canvas.height;
  if (cam.xrSession) {
    W = cam.W;
    H = cam.H;
  }

  // const tan_fovy = Math.tan(cam.fov_y * 0.5);
  // const tan_fovx = (tan_fovy * W) / H;
  // const focal_y = H / (2 * tan_fovy);
  // const focal_x = W / (2 * tan_fovx);
  let tan_fovy = Math.tan(cam.fov_y * 0.5);
  let tan_fovx = (tan_fovy * W) / H;
  let focal_y = H / (2 * tan_fovy);
  let focal_x = W / (2 * tan_fovx);

  // console.log("gt");
  // console.log("tan_fovx: ",tan_fovx, "tan_fovy: ",tan_fovy, "focal_y: ", focal_y,"focal_x: ", focal_x);
  // console.log("manual");

  if (cam.xrSession) {
    ({ tan_fovy, tan_fovx, focal_y, focal_x } = computeFOVFromProjection(
      cam.projMatrix
    ));
  }

  // update variables that will be sent to the server via a socket
  IMAGE_WIDTH = W;
  IMAGE_HEIGHT = H;
  FOCAL_X = focal_x;
  FOCAL_Y = focal_y;
  TANFOVX = focal_x;
  TANFOVY = focal_y;
  VIEWMATRIX = cam.viewMatrix;
  PROJMATRIX = cam.projMatrix;

  // computeFOVFromProjection(cam.vpm);

  gl.uniform1f(gl.getUniformLocation(program, "W"), W);
  gl.uniform1f(gl.getUniformLocation(program, "H"), H);
  gl.uniform1f(gl.getUniformLocation(program, "focal_x"), focal_x);
  gl.uniform1f(gl.getUniformLocation(program, "focal_y"), focal_y);
  gl.uniform1f(gl.getUniformLocation(program, "tan_fovx"), tan_fovx);
  gl.uniform1f(gl.getUniformLocation(program, "tan_fovy"), tan_fovy);
  gl.uniform1f(
    gl.getUniformLocation(program, "scale_modifier"),
    settings.scalingModifier
  );
  // gl.uniform3fv(gl.getUniformLocation(program, 'boxmin'), sceneMin)
  // gl.uniform3fv(gl.getUniformLocation(program, 'boxmax'), sceneMax)
  gl.uniform3fv(
    gl.getUniformLocation(program, "boxmin"),
    new Float32Array(sceneMin)
  );
  gl.uniform3fv(
    gl.getUniformLocation(program, "boxmax"),
    new Float32Array(sceneMax)
  );

  if (!cam || !cam.xrSession) {
    gl.uniform1i(gl.getUniformLocation(program, "eye_index"), 0);
    gl.uniformMatrix4fv(
      gl.getUniformLocation(program, "left_projmatrix"),
      false,
      cam.vpm
    );
    gl.uniformMatrix4fv(
      gl.getUniformLocation(program, "left_viewmatrix"),
      false,
      cam.vm
    );
  } else {
    if (cam.eyeIndex == 0) {
      gl.uniformMatrix4fv(
        gl.getUniformLocation(program, "left_projmatrix"),
        false,
        cam.vpm
      );
      gl.uniformMatrix4fv(
        gl.getUniformLocation(program, "left_viewmatrix"),
        false,
        cam.vm
      );
    } else {
      // Right eye
      gl.uniformMatrix4fv(
        gl.getUniformLocation(program, "right_projmatrix"),
        false,
        cam.vpm
      );
      gl.uniformMatrix4fv(
        gl.getUniformLocation(program, "right_viewmatrix"),
        false,
        cam.vm
      );
    }
  }
  // else {
  //   gl.uniformMatrix4fv(
  //     gl.getUniformLocation(program, "projmatrix"),
  //     false,
  //     cam.viewMatrix
  //   );
  //   gl.uniformMatrix4fv(
  //     gl.getUniformLocation(program, "viewmatrix"),
  //     false,
  //     cam.projMatrix
  //   );
  // }

  // Custom parameters
  gl.uniform1i(
    gl.getUniformLocation(program, "show_depth_map"),
    settings.debugDepth
  );
  // Draw
  gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, settings.maxGaussians);
  // Draw gizmo
  gizmoRenderer.render();

  if (cam.capture) {
    capture = true;
    cam.capture = false;
    console.log("cam capture is true");
  }
  if (capture) {
    capture = false;
    if (cam.pic_list.length) {
      takeScreenshot(cam.pic_list[cam.pic_list.length - 1]);
    } else {
      takeScreenshot();
    }
  }

  renderFrameRequest = null;

  // Progressively draw with higher resolution after the camera stops moving
  let nextResolution = Math.floor(resolution * 4 + 1) / 4;
  if (nextResolution - resolution < 0.1) nextResolution += 0.25;

  if (nextResolution <= 1 && !cam.needsWorkerUpdate && !isWorkerSorting) {
    const nextWidth = Math.round(canvasSize[0] * nextResolution);
    const nextHeight = Math.round(canvasSize[1] * nextResolution);

    if (renderTimeout != null) clearTimeout(renderTimeout);

    renderTimeout = setTimeout(
      () => requestRender(nextWidth, nextHeight, nextResolution),
      200
    );
  }

  if (startRecordingViewpoint && !recordViewpointInterval) {
    console.log("Starting recording viewpoint interval");
    recordViewpointInterval = setInterval(async () => {
      // send data to backend
      fetch(`http://127.0.0.1:5100/api/viewport_data`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          width: W, // MODIFY
          height: H,
          fx: focal_x,
          fy: focal_y,
          position: cam.xrSession
            ? cam.combinedPos
            : [cam.pos[0], cam.pos[1], cam.pos[2]], // MODIFY
          //  Maybe need to tranpose
          rotation: cam.rotationMatrix,
          timestamp: recordingTimestamps,
        }), // Send JSON data
      });
    }, RECORD_VIEWPOINT_FREQUENCY_MS);
  }
}

function getCurrentTime() {
  const now = new Date();
  return now.toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: true,
  });
}

function change_t_format(timestamp) {
  // const now = new Date();
  const now = new Date(timestamp);
  return now.toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: true,
  });
}

// Call the backend to run script, only works locally!
async function runScript(bandwidth = null, latency = null) {
  try {
    const response = await fetch(`http://127.0.0.1:5000/api/run_script`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ bandwidth, latency }),
    });
    const result = await response.json();
    console.log(result.message);
  } catch (error) {
    console.error("Error running script:", error);
    alert("Failed to execute script.");
  }
}


async function readFromBandwidthTraces(bandwidthTraceType) {
  settings.bandwidth_trace_type = bandwidthTraceType;
  // NOTE: when simulating the bandwidth traces, the user can still click on the 
  //       the bandwidth simulation on the top left, consider disabling it
  if (bandwidthTraceType.toLowerCase() == "none"){
    console.log("Bandwidth traces is None, do nothing...")
    return 
  }
  const filename = bandwidthTracesFilenames[bandwidthTraceType];
  console.log(`Start simulating bandwidth traces for filename: ${filename}`)
  try {
    const response = await fetch(`http://127.0.0.1:5000/api/simulate_bandwidth_traces`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ filename }),
    });
    const result = await response.json();
    console.log(result.message);
  } catch (error) {
    console.error("Error running script:", error);
    alert("Failed to execute script.");
  }

}

window.onload = main;
