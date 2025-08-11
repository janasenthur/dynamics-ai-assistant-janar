import React, { useState } from 'react';
import './App.css';
import axios from 'axios';

const API_BASE = process.env.REACT_APP_API_BASE || 'http://localhost:8000';

function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [model, setModel] = useState('mistral:7b');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [useRag, setUseRag] = useState(false);
  const [topK, setTopK] = useState(5);
  const [models, setModels] = useState([]);
  const [pullName, setPullName] = useState('');
  const [pulling, setPulling] = useState(false);
  const [specJson, setSpecJson] = useState('');
  const [generating, setGenerating] = useState(false);
  const [reqFolder, setReqFolder] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const [reqSpec, setReqSpec] = useState(null);
  const [reqGenerating, setReqGenerating] = useState(false);

  const sendMessage = async () => {
    if (!input.trim()) return;

    const userMessage = { text: input, sender: 'user' };
    setMessages((prev) => [...prev, userMessage]);
    setLoading(true);
    setError('');

    try {
      const response = await axios.post(`${API_BASE}/chat`, {
        message: input,
        model,
        rag: useRag,
        top_k: Number(topK) || 5,
      });

  const aiMessage = { text: response.data.response, sender: 'ai' };
      setMessages((prev) => [...prev, aiMessage]);
    } catch (e) {
      const detail = e?.response?.data?.detail || e.message || 'Unknown error';
      setMessages((prev) => [...prev, { text: `Error: ${detail}`, sender: 'error' }]);
      setError(detail);
    } finally {
      setInput('');
      setLoading(false);
    }
  };

  const pushHtmlMessage = (html, title = 'Summary') => {
    setMessages((prev) => [
      ...prev,
      { html, sender: 'ai', title },
    ]);
  };

  const analyzeRequirements = async () => {
    if (!reqFolder.trim()) {
      setError('Enter a local folder path to analyze.');
      return;
    }
    setAnalyzing(true);
    setError('');
    try {
      const body = {
        folder: reqFolder.trim(),
        model,
      };
      const res = await axios.post(`${API_BASE}/requirements/analyze`, body);
      setReqSpec(res.data.spec || null);
      // Also show a rich summary in the conversation window
      if (res.data.summary_html) {
        pushHtmlMessage(res.data.summary_html, 'Requirement Summary');
      }
    } catch (e) {
      setError(e?.response?.data?.detail || e.message);
    } finally {
      setAnalyzing(false);
    }
  };

  const generateFromFolder = async () => {
    if (!reqFolder.trim()) {
      setError('Enter a local folder path to analyze.');
      return;
    }
    setReqGenerating(true);
    setError('');
    try {
      const body = {
        folder: reqFolder.trim(),
        model,
        unique_name: reqSpec?.unique_name,
        friendly_name: reqSpec?.friendly_name,
        publisher_prefix: reqSpec?.publisher_prefix || 'new',
      };
      const res = await axios.post(`${API_BASE}/requirements/generate_zip`, body, { responseType: 'blob' });
      const blob = new Blob([res.data], { type: 'application/zip' });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${(reqSpec?.unique_name || 'solution')}_unpacked.zip`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      setError(e?.response?.data?.detail || e.message);
    } finally {
      setReqGenerating(false);
    }
  };

  const loadSampleSpec = async () => {
    try {
      const res = await fetch('/tools/solution_spec.sample.json');
      const txt = await res.text();
      setSpecJson(txt);
    } catch (e) {
      setSpecJson(`{
  "unique_name": "contoso_poc",
  "friendly_name": "Contoso POC",
  "version": "1.0.0.0",
  "publisher_prefix": "new",
  "entities": [
    {"logical_name": "project", "display_name": "Project", "attributes": [{"logical_name": "name", "data_type": "String", "required": true}]}
  ]
}`);
    }
  };

  const generateSolution = async () => {
    setGenerating(true);
    setError('');
    try {
      const body = JSON.parse(specJson);
      const res = await axios.post(`${API_BASE}/solutions/generate`, body, { responseType: 'blob' });
      const blob = new Blob([res.data], { type: 'application/zip' });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${body.unique_name || 'solution'}_unpacked.zip`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      setError(e?.response?.data?.detail || e.message);
    } finally {
      setGenerating(false);
    }
  };

  const doSearch = async () => {
    setError('');
    try {
      const res = await axios.post(`${API_BASE}/search`, { query: searchQuery, top_k: 5 });
      const items = (res.data.ids || []).map((id, i) => ({
        id,
        doc: (res.data.documents || [])[i],
        meta: (res.data.metadatas || [])[i],
        distance: (res.data.distances || [])[i],
      }));
      setSearchResults(items);
    } catch (e) {
      setError(e?.response?.data?.detail || e.message);
    }
  };

  const onUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError('');
    try {
      const form = new FormData();
      form.append('file', file);
      await axios.post(`${API_BASE}/upload`, form, { headers: { 'Content-Type': 'multipart/form-data' } });
      if (searchQuery) await doSearch();
    } catch (e) {
      setError(e?.response?.data?.detail || e.message);
    } finally {
      setUploading(false);
    }
  };

  const loadModels = async () => {
    try {
      const res = await axios.get(`${API_BASE}/models`);
      setModels(res.data.models || []);
    } catch (e) {
      // ignore
    }
  };

  const pullModel = async () => {
    if (!pullName.trim()) return;
    setPulling(true);
    setError('');
    try {
      await axios.post(`${API_BASE}/models/pull`, { name: pullName.trim() });
      await loadModels();
    } catch (e) {
      setError(e?.response?.data?.detail || e.message);
    } finally {
      setPulling(false);
    }
  };

  return (
    <div className="App">
      <h1>Dynamics 365 AI Assistant</h1>

      {error && <div className="error">{error}</div>}

      <div className="chat-container">
        {messages.map((msg, index) => (
          <div key={index} className={`message ${msg.sender}`}>
            <strong>{msg.sender === 'user' ? 'You' : (msg.title || 'AI')}:</strong>
            {msg.html ? (
              <div style={{ marginTop: 6 }} dangerouslySetInnerHTML={{ __html: msg.html }} />
            ) : (
              <span> {msg.text}</span>
            )}
          </div>
        ))}
        {loading && <div className="message ai">AI is thinking...</div>}
      </div>

      <div className="input-container">
        <select value={model} onChange={(e) => setModel(e.target.value)}>
          <option value="mistral:7b">mistral:7b (faster)</option>
          <option value="codellama:13b">codellama:13b (bigger)</option>
        </select>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && sendMessage()}
          placeholder="Ask about Dynamics 365 development..."
        />
        <label style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <input type="checkbox" checked={useRag} onChange={(e) => setUseRag(e.target.checked)} />
          Use RAG
        </label>
        <input style={{ width: 60 }} type="number" min={1} max={20} value={topK} onChange={(e) => setTopK(e.target.value)} title="top-k" />
        <button onClick={sendMessage} disabled={loading}>{loading ? 'Sending...' : 'Send'}</button>
        <label className="upload-label">
          <span>{uploading ? 'Uploading...' : 'Upload File'}</span>
          <input type="file" onChange={onUpload} style={{ display: 'none' }} />
        </label>
      </div>

      <div className="input-container">
        <input
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Search knowledge base..."
        />
        <button onClick={doSearch}>Search</button>
      </div>
      <div className="input-container">
        <button onClick={loadModels}>Refresh Models</button>
        <select value={model} onChange={(e) => setModel(e.target.value)}>
          {[model, ...models.filter(m => m !== model)].map((m, i) => (
            <option key={i} value={m}>{m}</option>
          ))}
        </select>
        <input value={pullName} onChange={(e) => setPullName(e.target.value)} placeholder="olllama model to pull (e.g., llama3.2:3b)" />
        <button onClick={pullModel} disabled={pulling}>{pulling ? 'Pulling...' : 'Pull model'}</button>
      </div>
      <div className="search-results">
        {searchResults.map((r, i) => (
          <div key={i}>
            <strong>{r.meta?.path || r.meta?.source_path || r.id}</strong>
            <p>{(r.doc || '').split('\n').slice(0, 2).join('\n')}</p>
          </div>
        ))}
      </div>

      <h2>Solution Generator</h2>
      <div className="input-container" style={{ alignItems: 'stretch' }}>
        <textarea
          rows={10}
          value={specJson}
          onChange={(e) => setSpecJson(e.target.value)}
          placeholder="Paste Solution Spec JSON here (unique_name, friendly_name, publisher_prefix, entities...)"
          style={{ width: '100%' }}
        />
        <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
          <button onClick={loadSampleSpec}>Load sample</button>
          <button onClick={generateSolution} disabled={generating}>{generating ? 'Generating...' : 'Generate ZIP'}</button>
        </div>
      </div>

      <h2>Requirements → Unpacked Solution</h2>
      <div className="input-container" style={{ alignItems: 'center', gap: 8 }}>
        <input
          value={reqFolder}
          onChange={(e) => setReqFolder(e.target.value)}
          placeholder="Enter local folder path with requirement log files (e.g., C:\\Users\\me\\Documents\\Reqs)"
          style={{ flex: 1 }}
        />
        <button onClick={analyzeRequirements} disabled={analyzing}>{analyzing ? 'Analyzing...' : 'Analyze'}</button>
        <button onClick={generateFromFolder} disabled={reqGenerating}>{reqGenerating ? 'Generating...' : 'Generate ZIP from folder'}</button>
      </div>
      {reqSpec && (
        <div className="input-container" style={{ alignItems: 'stretch' }}>
          <textarea
            rows={8}
            value={JSON.stringify(reqSpec, null, 2)}
            readOnly
            style={{ width: '100%' }}
          />
        </div>
      )}
    </div>
  );
}

export default App;
