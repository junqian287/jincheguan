import { Composition } from "remotion";
import { FeatureDemoVideo } from "./FeatureDemoVideo";

const FPS = 30;
const DURATION = 210;
const WIDTH = 1280;
const HEIGHT = 800;

const compositions = [
  { id: "FeatureInventory", feature: "inventory" },
  { id: "FeatureProcurement", feature: "procurement" },
  { id: "FeatureAssistant", feature: "assistant" },
  { id: "FeatureVehicleStatus", feature: "vehicle-status" },
  { id: "FeatureFinance", feature: "finance" },
] as const;

export const RemotionRoot = () => {
  return (
    <>
      {compositions.map((composition) => (
        <Composition
          key={composition.id}
          id={composition.id}
          component={FeatureDemoVideo}
          durationInFrames={DURATION}
          fps={FPS}
          width={WIDTH}
          height={HEIGHT}
          defaultProps={{ feature: composition.feature }}
        />
      ))}
    </>
  );
};
