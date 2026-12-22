import { HERO_IMAGE } from "../../utils/constants.js";

export default function PageBackground() {
  return (
    <div className="backdrop" aria-hidden="true">
      <img src={HERO_IMAGE} alt="" fetchpriority="high" draggable="false" />
    </div>
  );
}
