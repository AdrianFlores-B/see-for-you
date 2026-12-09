// Camera: show the live video and take photos from it.

import { useCallback, useEffect, useRef, useState } from "react";

/** Draw any image source on a canvas, shrunk so its longest side is `maxSide`. */
function toJpeg(source, width, height, maxSide) {
  const scale = Math.min(1, maxSide / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.getContext("2d").drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.85);
}

/** Turn a photo file chosen by the user into a (smaller) JPEG data URL. */
export async function fileToJpeg(file, maxSide) {
  const bitmap = await createImageBitmap(file);
  return toJpeg(bitmap, bitmap.width, bitmap.height, maxSide);
}

/**
 * React hook for the camera.
 *   videoRef   attach it to a <video> element
 *   state      "off" | "on" | "error"
 *   start()    ask for permission and start the video
 *   capture(n) take a photo (JPEG data URL), longest side n pixels
 */
export function useCamera() {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [state, setState] = useState("off");

  const start = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: {
          facingMode: { ideal: "environment" }, // the back camera of a phone
          width: { ideal: 1920 },
          height: { ideal: 1080 },
        },
      });
      streamRef.current = stream;
      videoRef.current.srcObject = stream;
      await videoRef.current.play();
      setState("on");
      return true;
    } catch {
      setState("error"); // no camera, or the user said no
      return false;
    }
  }, []);

  const capture = useCallback((maxSide) => {
    const video = videoRef.current;
    return toJpeg(video, video.videoWidth, video.videoHeight, maxSide);
  }, []);

  // Turn the camera off when the page is closed.
  useEffect(() => () => streamRef.current?.getTracks().forEach((track) => track.stop()), []);

  return { videoRef, state, start, capture };
}
