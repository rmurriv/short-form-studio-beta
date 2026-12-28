// This short's graphics. Replace the example: one block per beat, each timed with said("<phrase>").
import React from "react";
import { Area, data, Label, Panel, said } from "./Kit";

export const Scene: React.FC = () => {
  const start = said(data.words[0].word);
  return (
    <Area>
      <Panel at={start + 0.3} out={start + 3.5}><Label>Your idea</Label></Panel>
    </Area>
  );
};
