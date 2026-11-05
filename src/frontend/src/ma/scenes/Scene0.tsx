import { motion, useTransform } from "motion/react";
import frag from "./scene0.frag?raw";
import type { LayerProps, SceneDef } from "./types";

function Layer({ q }: LayerProps) {
  const opacity = useTransform(q, [0, 0.6], [1, 0]);
  const y = useTransform(q, [0, 1], [0, -40]);
  return (
    <motion.div className="ma-layer-inner ma-lean-left" style={{ opacity, y }}>
      <p className="ma-glyph" lang="ja" aria-hidden="true">
        間
      </p>
      <p className="ma-caption ma-caption-latin">nothing to do here</p>
    </motion.div>
  );
}

const scene: SceneDef = {
  index: 0,
  id: "shiro",
  title: "白",
  frag,
  accent: "--ma-shu",
  Layer,
};

export default scene;
