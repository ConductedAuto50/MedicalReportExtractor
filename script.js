let extractedData = null;
let uploadedFile = null;

// Get DOM elements
const uploadBox = document.getElementById("uploadBox");
const fileInput = document.getElementById("fileInput");
const uploadBtn = document.getElementById("uploadBtn");
const fileInfo = document.getElementById("fileInfo");
const fileName = document.getElementById("fileName");
const processBtn = document.getElementById("processBtn");
const loading = document.getElementById("loading");
const results = document.getElementById("results");
const patientInfo = document.getElementById("patientInfo");
const testsBody = document.getElementById("testsBody");
const downloadBtn = document.getElementById("downloadBtn");
const resetBtn = document.getElementById("resetBtn");

// Upload button click
uploadBtn.addEventListener("click", () => {
  fileInput.click();
});

// Upload box click
uploadBox.addEventListener("click", (e) => {
  if (e.target !== uploadBtn) {
    fileInput.click();
  }
});

// File input change
fileInput.addEventListener("change", (e) => {
  handleFileSelect(e.target.files[0]);
});

// Drag and drop
uploadBox.addEventListener("dragover", (e) => {
  e.preventDefault();
  uploadBox.classList.add("dragover");
});

uploadBox.addEventListener("dragleave", () => {
  uploadBox.classList.remove("dragover");
});

uploadBox.addEventListener("drop", (e) => {
  e.preventDefault();
  uploadBox.classList.remove("dragover");
  const file = e.dataTransfer.files[0];
  if (file && file.type === "application/pdf") {
    handleFileSelect(file);
  } else {
    alert("Please upload a PDF file");
  }
});

// Handle file selection
function handleFileSelect(file) {
  if (!file) return;

  if (file.type !== "application/pdf") {
    alert("Please upload a PDF file");
    return;
  }

  uploadedFile = file;
  fileName.textContent = file.name;
  uploadBox.style.display = "none";
  fileInfo.style.display = "block";
}

// Process button click
processBtn.addEventListener("click", async () => {
  if (!uploadedFile) return;

  // Show loading
  fileInfo.style.display = "none";
  loading.style.display = "block";
  results.style.display = "none";

  // Create FormData
  const formData = new FormData();
  formData.append("file", uploadedFile);

  try {
    // Send to backend
    const response = await fetch("http://localhost:5000/extract", {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      throw new Error("Failed to process file");
    }

    extractedData = await response.json();

    // Hide loading and show results
    loading.style.display = "none";
    displayResults(extractedData);
  } catch (error) {
    loading.style.display = "none";
    alert("Error processing file: " + error.message);
    console.error("Error:", error);
  }
});

// Display results
function displayResults(data) {
  // Display patient information
  patientInfo.innerHTML = "";
  if (data.patient_data) {
    for (const [key, value] of Object.entries(data.patient_data)) {
      const card = document.createElement("div");
      card.className = "info-card";
      card.innerHTML = `
                <div class="info-label">${key}</div>
                <div class="info-value">${value || "N/A"}</div>
            `;
      patientInfo.appendChild(card);
    }
  }

  // Display test results
  testsBody.innerHTML = "";
  if (data.tests && data.tests.length > 0) {
    data.tests.forEach((test) => {
      const row = document.createElement("tr");
      row.innerHTML = `
                <td>${test.test_name || "N/A"}</td>
                <td>${test.result || "N/A"}</td>
                <td>${test.unit || "N/A"}</td>
                <td>${test.remarks || "-"}</td>
            `;
      testsBody.appendChild(row);
    });
  } else {
    testsBody.innerHTML =
      '<tr><td colspan="4" style="text-align: center;">No tests found</td></tr>';
  }

  results.style.display = "block";
}

// Download JSON
downloadBtn.addEventListener("click", () => {
  if (!extractedData) return;

  const dataStr = JSON.stringify(extractedData, null, 2);
  const blob = new Blob([dataStr], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "extracted_report.json";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
});

// Reset
resetBtn.addEventListener("click", () => {
  extractedData = null;
  uploadedFile = null;
  fileInput.value = "";
  results.style.display = "none";
  uploadBox.style.display = "block";
  fileInfo.style.display = "none";
});
