import { useEffect, useState } from "react";
import App from "./App";
import DetectPage from "./DetectPage";

function currentRoute() {
  return window.location.hash === "#/detect" ? "detect" : "benchmark";
}

export default function Root() {
  const [route, setRoute] = useState(currentRoute);

  useEffect(() => {
    const onChange = () => setRoute(currentRoute());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  return (
    <>
      <nav className="nav">
        <a href="#/" className={route === "benchmark" ? "active" : ""}>
          Benchmark
        </a>
        <a href="#/detect" className={route === "detect" ? "active" : ""}>
          Detect
        </a>
      </nav>
      {route === "detect" ? <DetectPage /> : <App />}
    </>
  );
}
