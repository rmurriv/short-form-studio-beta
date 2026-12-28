import React from "react";
import { Composition, registerRoot } from "remotion";
import { data } from "./Kit";
import { Scene } from "./Scene";

registerRoot(() => (
  <Composition id="Scene" component={Scene} width={1080} height={1920} fps={data.fps} durationInFrames={data.frames} />
));
