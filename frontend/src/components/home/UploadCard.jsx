import { useRef, useState } from "react";
import Button from "../common/Button.jsx";
import DropZone from "../common/DropZone.jsx";
import { fileProblem } from "../../utils/uploads.js";
import { MAX_UPLOAD_MB } from "../../utils/constants.js";

function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
      <path d="M12 16V3m-6 6 6-6 6 6M3 14v7h18v-7" />
    </svg>
  );
}

function FileIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M5 2h9l5 5v15H5zM14 2v6h5M8 12h8m-8 5h6" />
    </svg>
  );
}

export default function UploadCard({ onAnalyze, onSample }) {
  const picker = useRef(null);
  const [file, setFile] = useState(null);
  const [message, setMessage] = useState(null);
  function choose(candidate) {
    const issue = fileProblem(candidate);
    setFile(issue ? null : candidate);
    setMessage(issue?.message);
  }

  return (
    <div className="upload">
      <div className="upload__buttons">
        {file ? (
          <Button onClick={() => onAnalyze(file)}>Analyze stats</Button>
        ) : (
          <Button icon={<UploadIcon />} onClick={() => picker.current.openPicker()}>Upload screenshot</Button>
        )}
        <Button variant="secondary" icon={<FileIcon />} onClick={onSample}>Sample report</Button>
      </div>
      {file && (
        <div className="upload__file">
          <span title={file.name}>{file.name}</span>
          <button onClick={() => setFile(null)} aria-label="Remove screenshot">×</button>
        </div>
      )}
      <DropZone ref={picker} inline onFile={choose} error={message}
        prompt={file ? "Choose a different screenshot" : `Drag and drop or paste an image up to ${MAX_UPLOAD_MB} MB`} />
    </div>
  );
}
