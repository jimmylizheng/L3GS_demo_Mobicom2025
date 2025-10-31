
  // const url = `http://127.0.0.1:5000/api/load_scene?scene=${encodeURIComponent(
  //   scene
  // )}`; // specify the port
  
let eventSource;
// Listen for messages from the main thread
onmessage = function (event) {
  const { scene, file, newUrl, allGaussiansCached} = event.data;
  let url;
  if (eventSource){
    console.log("Found existing SSE connection, closing...")
    eventSource.close();
  }
  if (newUrl){
    if (newUrl == "preload") {
      console.log("Preloading, don't need to actually establish");
      postMessage(allGaussiansCached)
      return;
    }; 
    url = `${newUrl}?scene=${encodeURIComponent(
      scene
    )}`;
  } else {
    url = `http://127.0.0.1:5100/api/load_scene?scene=${encodeURIComponent(
      scene
    )}`;
  }

  console.log("URL is", url)


  let allGaussians = {
    gaussians: {
      colors: [],
      cov3Ds: [],
      opacities: [],
      positions: [],
      count: 0,
      sceneMin: new Array(3).fill(Infinity),
      sceneMax: new Array(3).fill(-Infinity),
      gaussianCount: 0,
      total_gs_num: 0,
    },
  };

  let partialGaussians = {
    gaussians: {
      colors: [],
      cov3Ds: [],
      opacities: [],
      positions: [],
      count: 0,
      sceneMin: new Array(3).fill(Infinity),
      sceneMax: new Array(3).fill(-Infinity),
      gaussianCount: 0,
      total_gs_num: 0,
    },
    bw_info:{
      bandwidthMbps: 0,
      BW_timestep: Date.now(),
      batch_id_ack: -1,
    }
  };

  // Create a StreamableReader from a URL Response object
  if (scene != null) {
    // const url = `http://127.0.0.1:5000/api/load_scene?scene=${encodeURIComponent(
    //   scene
    // )}`; // specify the port

    // proxy url for toxic proxy
    // const url = `http://127.0.0.1:5100/api/load_scene?scene=${encodeURIComponent(
    //   scene
    // )}`; // specify the port

    try {
      console.log("start to process SSE stream");

      // use EventSource to process SSE stream
      eventSource = new EventSource(url);

      // Used to calculate the bandwidth
      let sentTime = null;
      let receivedTime = null;
      eventSource.onmessage = async function (event) {
        // Used to calculate the bandwidth
        const responseData = JSON.parse(event.data);
        if (responseData.type == "timestamps") {
          // sentTime = new Date(responseData.timestamps * 1000);
          sentTime = performance.now();
        } else {

          // receivedTime = new Date(responseData.timestamps * 1000);
          receivedTime = performance.now();
          const timeElapsed = ((receivedTime - sentTime) / 1000).toPrecision(
            10
          ); // in seconds
          const dataSize = new TextEncoder().encode(event.data).length; // Size in bytes
          // const elapsedTime = (performance.now() - startTime) / 1000; // Convert to seconds
          // if (elapsedTime > 0) {
          //   const bandwidthBps = totalBytes / elapsedTime; // Bytes per second
          //   const bandwidthKbps = bandwidthBps / 1024; // Kilobits per second
          //   const bandwidthMbps = bandwidthKbps / 1024; // Megabits per second
          //   console.log(`Bandwidth: ${bandwidthMbps.toFixed(2)} Mbps`);
          // }
          // parse the received data for each batch

          let bandwidthBps = (dataSize * 8) / timeElapsed;
          // console.log(`Downloaded ${bandwidthBps} bits in ${timeElapsed}`);
          const bandwidthMbps = bandwidthBps / (1024 * 1024); // in megabits per second
          // send the bw info to the main thread
          partialGaussians.bw_info.bandwidthMbps = bandwidthMbps;
          partialGaussians.bw_info.BW_timestep = Date.now();
          partialGaussians.bw_info.batch_id_ack = responseData.gaussians.batch_id;
          // console.log(`Estimated bandwidth: ${bandwidthMbps.toFixed(2)} Mbps`);

          // append new data to current data
          allGaussians.gaussians.count += responseData.gaussians.count;
          // allGaussians.gaussians.colors = allGaussians.gaussians.colors.concat(responseData.gaussians.colors);
          // allGaussians.gaussians.cov3Ds = allGaussians.gaussians.cov3Ds.concat(responseData.gaussians.cov3Ds);
          // allGaussians.gaussians.opacities = allGaussians.gaussians.opacities.concat(responseData.gaussians.opacities);
          // allGaussians.gaussians.positions = allGaussians.gaussians.positions.concat(responseData.gaussians.positions);

          allGaussians.gaussians.gaussianCount = allGaussians.gaussians.count;
          // **update sceneMin and sceneMax for each batch**
          // allGaussians.gaussians.sceneMin = responseData.gaussians.sceneMin
          // allGaussians.gaussians.sceneMax = responseData.gaussians.sceneMax

          partialGaussians.gaussians.count = responseData.gaussians.count;
          partialGaussians.gaussians.colors = responseData.gaussians.colors;
          partialGaussians.gaussians.cov3Ds = responseData.gaussians.cov3Ds;
          partialGaussians.gaussians.opacities = responseData.gaussians.opacities;
          partialGaussians.gaussians.positions = responseData.gaussians.positions;
          // **update sceneMin and sceneMax for each batch**
          partialGaussians.gaussians.sceneMin = responseData.gaussians.sceneMin;
          partialGaussians.gaussians.sceneMax = responseData.gaussians.sceneMax;

          partialGaussians.gaussians.total_gs_num = responseData.gaussians.total_gs_num;

          // process the received 3DGS data
          // postMessage(allGaussians); // send the accumulated 3DGS data to the main thread
          postMessage(partialGaussians); // send partial 3DGS data to the main thread

          // close the event souorce
          if (
            responseData.gaussians.total_gs_num <=
            allGaussians.gaussians.gaussianCount
          ) {
            eventSource.close();
            console.log("EventSource connection closed.");
          }

          // reset the start time
          // startTime = performance.now();
        }
      };

      // eventSource.onerror = function(event) {
      //     // deal with the error situation
      //     console.error('Error occurred in SSE stream:', event);
      //     eventSource.close();
      // };

      eventSource.onopen = function () {
        console.log("SSE connection established");
      };
    } catch (error) {
      console.error("Error loading scene:", error);
      return;
    }
  } else {
    throw new Error("No scene or file specified");
  }
};
