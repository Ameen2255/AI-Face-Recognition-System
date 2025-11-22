async function fetchStatus() {
    try {
        const response = await fetch("/live/status");
        const data = await response.json();
        document.getElementById("status-text").innerText = data.status || "-";
        document.getElementById("name-text").innerText = data.name || "-";
        document.getElementById("batch-text").innerText = data.batch || "-";
        document.getElementById("student-id-text").innerText = data.student_uid || "-";
        document.getElementById("admission-year-text").innerText = data.admission_year || "-";
        document.getElementById("guardian-text").innerText = data.guardian_name || "-";
        document.getElementById("mother-text").innerText = data.mother_name || "-";
        document.getElementById("phone-text").innerText = data.phone_number || "-";
        document.getElementById("time-text").innerText = data.message || "-";
        
        // Handle student photo
        const photoContainer = document.getElementById("student-photo-container");
        const photoImg = document.getElementById("student-photo");
        if (data.photo_path && data.name && data.name !== "-") {
            // Build photo URL - photo_path is stored as "uploads/profile_photos/filename.jpg"
            // Flask serves static files, so URL should be /static/uploads/profile_photos/filename.jpg
            let photoUrl = data.photo_path;
            if (!photoUrl.startsWith('/')) {
                photoUrl = `/static/${photoUrl}`;
            }
            photoImg.src = photoUrl;
            photoImg.onerror = function() {
                // If image fails to load, hide container
                photoContainer.style.display = "none";
            };
            photoImg.onload = function() {
                // Show container when image loads successfully
                photoContainer.style.display = "block";
            };
            // Try to load the image
            photoContainer.style.display = "block";
        } else {
            photoContainer.style.display = "none";
        }
    } catch (err) {
        console.error(err);
    }
}

async function adjustLiveZoom(action) {
    await fetch("/live/zoom", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action})
    });
}

setInterval(fetchStatus, 500);
fetchStatus();

