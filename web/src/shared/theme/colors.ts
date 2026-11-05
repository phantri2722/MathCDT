export type ColorSwatch = { name: string; hex: string };
export type ColorFamily = { name: string; swatches: ColorSwatch[] };

export const colorFamilies: ColorFamily[] = [
  {
    name: "Neutral",
    swatches: [
      { name: "Neutral 100", hex: "#0A0A0A" },
      { name: "Neutral 90", hex: "#424242" },
      { name: "Neutral 80", hex: "#616161" },
      { name: "Neutral 70", hex: "#757575" },
      { name: "Neutral 60", hex: "#9E9E9E" },
      { name: "Neutral 50", hex: "#C2C2C2" },
      { name: "Neutral 40", hex: "#E0E0E0" },
      { name: "Neutral 30", hex: "#EDEDED" },
      { name: "Neutral 20", hex: "#F5F5F5" },
      { name: "Neutral 10", hex: "#FFFFFF" },
    ],
  },
  {
    name: "Primary",
    swatches: [
      { name: "Primary main", hex: "#5E47D2" },
      { name: "Primary bg color", hex: "#F7F5FF" },
      { name: "Primary pressed", hex: "#220F80" },
      { name: "Primary hover", hex: "#694DF9" },
      { name: "Primary focus", hex: "#E2DCFF" },
      { name: "Primary border", hex: "#BCB0F5" },
    ],
  },
  {
    name: "Success",
    swatches: [
      { name: "Success main", hex: "#21725E" },
      { name: "Success bg color", hex: "#E7FAF5" },
      { name: "Success pressed", hex: "#164C3F" },
      { name: "Success hover", hex: "#1B5F4E" },
      { name: "Success focus", hex: "#C8EBE2" },
      { name: "Success border", hex: "#B5D0C9" },
    ],
  },
  {
    name: "Warning",
    swatches: [
      { name: "Warning main", hex: "#E0CE2C" },
      { name: "Warning bg color", hex: "#FEFADC" },
      { name: "Warning pressed", hex: "#95891D" },
      { name: "Warning hover", hex: "#BBAC25" },
      { name: "Warning focus", hex: "#FDF8CF" },
      { name: "Warning border", hex: "#F5EFB9" },
    ],
  },
  {
    name: "Danger",
    swatches: [
      { name: "Danger main", hex: "#A82525" },
      { name: "Danger bg color", hex: "#FFE8E8" },
      { name: "Danger pressed", hex: "#541212" },
      { name: "Danger hover", hex: "#8C1F1F" },
      { name: "Danger focus", hex: "#FFDFDF" },
      { name: "Danger border", hex: "#E2B6B6" },
    ],
  },
  {
    name: "Info",
    swatches: [
      { name: "Info main", hex: "#0023DD" },
      { name: "Info bg color", hex: "#EBEEFF" },
      { name: "Info pressed", hex: "#001793" },
      { name: "Info hover", hex: "#001DB8" },
      { name: "Info focus", hex: "#E2E7FF" },
      { name: "Info border", hex: "#AAB6F4" },
    ],
  },
];

