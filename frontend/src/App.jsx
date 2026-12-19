import Workspace from './components/Workspace.jsx';import {useTelemetry} from './hooks/useTelemetry.js';import './workspace.css';import './features.css';import './nightmode.css';import './community-chat.css';
export default function App(){useTelemetry();return <Workspace/>}
