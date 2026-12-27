/* ==========================================================================
   StreamNet - Client-Side JavaScript
   Handles mobile nav, alert dismissal, upload validation/progress,
   HTML5 video duration extraction, player shortcuts, and dashboard refresh.
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  initMobileNav();
  initAlertDismiss();
  initUploadForm();
  initPlayerControls();
  initDashboardRefresh();
});

function initMobileNav() {
  const toggle = document.getElementById("navToggle");
  const links = document.getElementById("navLinks");
  if (!toggle || !links) return;

  toggle.addEventListener("click", () => {
    const isOpen = links.classList.toggle("open");
    toggle.setAttribute("aria-expanded", String(isOpen));
  });
}

function initAlertDismiss() {
  document.querySelectorAll(".alert-close").forEach((btn) => {
    btn.addEventListener("click", () => {
      const alert = btn.closest(".alert");
      if (alert) alert.remove();
    });
  });
}

function formatBytesClient(bytes) {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return index === 0 ? `${Math.round(value)} ${units[index]}` : `${value.toFixed(2)} ${units[index]}`;
}

function formatDurationSeconds(totalSeconds) {
  if (!Number.isFinite(totalSeconds) || totalSeconds <= 0) return "N/A";
  const secs = Math.floor(totalSeconds);
  const h = Math.floor(secs / 3600);
  const m = Math.floor((secs % 3600) / 60);
  const s = secs % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }
  return `${m}:${String(s).padStart(2, "0")}`;
}

function initUploadForm() {
  const form = document.getElementById("uploadForm");
  if (!form) return;

  const fileInput = document.getElementById("videoFile");
  const dropzone = document.getElementById("dropzone");
  const fileLabel = document.getElementById("fileLabel");
  const fileMeta = document.getElementById("fileMeta");
  const durationInput = document.getElementById("duration");
  const messageBox = document.getElementById("uploadMessage");
  const progressWrapper = document.getElementById("progressWrapper");
  const progressBar = document.getElementById("progressBar");
  const progressPercent = document.getElementById("progressPercent");
  const progressStatus = document.getElementById("progressStatus");
  const uploadBtn = document.getElementById("uploadBtn");

  const allowedExts = ["mp4", "webm", "mov"];
  const maxBytes = Number(form.dataset.maxBytes || 524288000);

  function showMessage(text, type) {
    messageBox.className = `alert alert-${type}`;
    messageBox.textContent = text;
  }

  function inspectSelectedFile(file) {
    if (!file) return;
    fileLabel.textContent = file.name;
    fileMeta.textContent = `Size: ${formatBytesClient(file.size)}`;
    durationInput.value = "N/A";

    const ext = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
    if (!allowedExts.includes(ext)) {
      showMessage("Invalid file format. Please select an MP4, WebM, or MOV video.", "error");
      return;
    }
    if (file.size > maxBytes) {
      showMessage(`File is too large. Maximum allowed size is ${formatBytesClient(maxBytes)}.`, "error");
      return;
    }
    messageBox.className = "alert hidden";

    // Read duration client-side using a temporary HTML5 video element
    const probe = document.createElement("video");
    probe.preload = "metadata";
    const objectUrl = URL.createObjectURL(file);
    probe.onloadedmetadata = () => {
      const formatted = formatDurationSeconds(probe.duration);
      durationInput.value = formatted;
      fileMeta.textContent = `Size: ${formatBytesClient(file.size)} • Duration: ${formatted}`;
      URL.revokeObjectURL(objectUrl);
    };
    probe.onerror = () => {
      URL.revokeObjectURL(objectUrl);
    };
    probe.src = objectUrl;
  }

  fileInput.addEventListener("change", () => inspectSelectedFile(fileInput.files[0]));

  ["dragenter", "dragover"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
  });

  ["dragleave", "drop"].forEach((evt) => {
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });

  dropzone.addEventListener("drop", (e) => {
    if (e.dataTransfer && e.dataTransfer.files.length > 0) {
      fileInput.files = e.dataTransfer.files;
      inspectSelectedFile(fileInput.files[0]);
    }
  });

  form.addEventListener("submit", (e) => {
    e.preventDefault();

    const file = fileInput.files[0];
    if (!file) {
      showMessage("Please select a video file before uploading.", "error");
      return;
    }
    const ext = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
    if (!allowedExts.includes(ext)) {
      showMessage("Invalid file format. Allowed formats: MP4, WebM, MOV.", "error");
      return;
    }
    if (file.size > maxBytes) {
      showMessage(`File is too large. Maximum allowed size is ${formatBytesClient(maxBytes)}.`, "error");
      return;
    }

    const formData = new FormData(form);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", form.action, true);
    xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");

    uploadBtn.disabled = true;
    progressWrapper.classList.remove("hidden");
    progressBar.style.width = "0%";
    progressPercent.textContent = "0%";
    progressStatus.textContent = "Uploading over HTTP POST...";
    messageBox.className = "alert hidden";

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        const pct = Math.round((event.loaded / event.total) * 100);
        progressBar.style.width = `${pct}%`;
        progressPercent.textContent = `${pct}%`;
        if (pct >= 100) {
          progressStatus.textContent = "Saving video and metadata on server...";
        }
      }
    };

    xhr.onload = () => {
      uploadBtn.disabled = false;
      let payload = null;
      try {
        payload = JSON.parse(xhr.responseText);
      } catch (_err) {
        payload = null;
      }

      if (xhr.status >= 200 && xhr.status < 300 && payload && payload.ok) {
        progressBar.style.width = "100%";
        progressPercent.textContent = "100%";
        progressStatus.textContent = "Complete! Redirecting to player...";
        showMessage(payload.message || "Upload successful!", "success");
        setTimeout(() => {
          window.location.href = payload.redirect_url;
        }, 700);
      } else {
        const errMsg = (payload && payload.error) || "Upload failed. Please try again.";
        progressStatus.textContent = "Upload failed";
        showMessage(errMsg, "error");
      }
    };

    xhr.onerror = () => {
      uploadBtn.disabled = false;
      progressStatus.textContent = "Network error";
      showMessage("A network error occurred while uploading. Check that Flask is running.", "error");
    };

    xhr.send(formData);
  });
}

function initPlayerControls() {
  const player = document.getElementById("streamPlayer");
  if (!player) return;

  const backBtn = document.getElementById("seekBackBtn");
  const fwdBtn = document.getElementById("seekFwdBtn");
  const muteBtn = document.getElementById("muteBtn");
  const speedSelect = document.getElementById("speedSelect");
  const fullscreenBtn = document.getElementById("fullscreenBtn");

  if (backBtn) {
    backBtn.addEventListener("click", () => {
      player.currentTime = Math.max(0, player.currentTime - 10);
    });
  }

  if (fwdBtn) {
    fwdBtn.addEventListener("click", () => {
      if (Number.isFinite(player.duration)) {
        player.currentTime = Math.min(player.duration, player.currentTime + 10);
      } else {
        player.currentTime += 10;
      }
    });
  }

  if (muteBtn) {
    muteBtn.addEventListener("click", () => {
      player.muted = !player.muted;
      muteBtn.textContent = player.muted ? "Unmute" : "Mute";
    });
  }

  if (speedSelect) {
    speedSelect.addEventListener("change", () => {
      player.playbackRate = Number(speedSelect.value) || 1;
    });
  }

  if (fullscreenBtn) {
    fullscreenBtn.addEventListener("click", () => {
      if (document.fullscreenElement) {
        document.exitFullscreen();
      } else if (player.requestFullscreen) {
        player.requestFullscreen();
      }
    });
  }
}

function initDashboardRefresh() {
  const btn = document.getElementById("refreshStatsBtn");
  if (!btn) return;

  btn.addEventListener("click", async () => {
    btn.disabled = true;
    const original = btn.textContent;
    btn.textContent = "Refreshing...";
    try {
      const res = await fetch("/api/stats");
      if (!res.ok) throw new Error("Failed to load stats");
      const data = await res.json();

      const set = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
      };

      set("statTotalVideos", data.total_videos);
      set("statStorage", data.total_storage_formatted);
      set("statRequests", data.total_streaming_requests);
      set("stat206", data.range_206_count);
      set("stat200", data.full_200_count);
      set("stat416", data.invalid_416_count);
      set("statBytes", data.total_bytes_formatted);
      set("statActive", data.active_sessions);
      set("statResponseMs", data.avg_response_time_ms);
    } catch (_err) {
      // Keep existing values if refresh fails
    } finally {
      btn.disabled = false;
      btn.textContent = original;
    }
  });
}
