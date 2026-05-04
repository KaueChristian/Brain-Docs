import { useState, type ChangeEvent } from 'react';

const FileUploadComponent = () => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadStatus, setUploadStatus] = useState<string>('');

  // 1. Capture the file when selected
  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      setSelectedFile(e.target.files[0]);
    }
  };

  // 2. Send the file to FastAPI when the button is clicked
  const handleUpload = async () => {
    if (!selectedFile) {
      setUploadStatus('Please select a file first.');
      return;
    }

    const formData = new FormData();
    formData.append('file', selectedFile);

    try {
      setUploadStatus('Uploading...');
      const response = await fetch('http://localhost:8000/upload-file', {
        method: 'POST',
        body: formData,
      });

      if (response.ok) {
        const data = await response.json();
        setUploadStatus(`Success! Uploaded: ${data.filename}`);
        setSelectedFile(null); // Clear state after success
      } else {
        setUploadStatus('Upload failed.');
      }
    } catch (error) {
      setUploadStatus('Error connecting to server.');
    }
  };

  return (
    <div style={{ padding: '20px', border: '1px solid #ccc' }}>
      <input type="file" onChange={handleFileChange} />
      
      {selectedFile && (
        <div className="flex flex-col gap-2">
          <span>📎 Attached: {selectedFile.name}</span>
          <span>📎 Size: {Math.ceil(selectedFile.size / 1024)} KB</span>
          <span>📎 Type: {selectedFile.type}</span>
        </div>
      )}

      <button 
        onClick={handleUpload} 
        style={{ marginTop: '10px', display: 'block' }}
      >
        Send to AI
      </button>

      <p>{uploadStatus}</p>
    </div>
  );
};

export default FileUploadComponent;