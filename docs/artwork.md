# 留白的图标与插画

折纸鹤标志是手绘矢量图形。源文件为 [icon.svg](../assets/icon.svg)，[PNG](../assets/icon.png) 和 [Windows ICO](../assets/app.ico) 由 [tools/icons.py](../tools/icons.py) 从同一份矢量图编译。Windows 图标包含 16、20、24、32、40、48、64、96、128 和 256 像素版本。

首页的[日景](../ui/lake.png)和[夜景](../ui/lake-night.png)由内置 imagegen 生成，打包后从本地加载。生成仅用于制作静态插画，客户端没有集成图像生成服务。夜景以下午湖面的成图为参考，保留纸鹤位置和飞行轨迹。

## 日景提示词

```text
Use case: stylized-concept
Asset type: original horizontal panoramic illustration for the right side of a Windows disk-cleaner overview banner. Artwork only, absolutely no UI, letters, icons, labels, watermarks or borders.
Primary request: A single beautiful white folded paper origami crane in flight over a hazy blue alpine lake and overlapping cobalt hills, poetic contemporary Chinese minimalism. Airy crisp sunlit editorial art, easy and uplifting. A real three-dimensional folded-paper crane, long elegant pointed beak and slender neck looking slightly upward to the RIGHT, sculptural asymmetric raised wings, angular tail, white paper and luminous ice-blue shaded folds. The crane is the main focal point. A small warm ivory sun, a couple of tiny remote bird silhouettes, and a calm lake with just a few thin horizontal reflection lines. A soft whisper of a curving white flight trail. A landscape with a strong design sense and a few large, beautiful, clean shapes. Smooth paper-cut silhouettes of receding, rolling misty mountains, subtle atmospheric soft gradients, slight paper grain. Pale blue in the distance, clear cornflower and rich saturated ultramarine in the very bottom right, periwinkle accents. Bright nearly white soft sky on the left blending to cornflower blue sky at the right. No trees, no vegetation, no city, no people.
Composition/framing: extra wide panoramic 3:1 horizontal composition, full bleed. Crane centered at 68% from left and 45% from top and spans roughly 27% of canvas width, entirely visible with generous sky above its wing. Sun further right, small and subtle. Deepest hills flowing into the lower right corner, gentle lake horizon in the lower third. The entire left third is empty, pale, misty ice-blue negative space, all scenery gently fades toward the left. Quiet and considered, modern premium software brand. Avoid glossy 3D icons, neon, polygons on mountains, frills, drop shadows, or busy detail.
```

## 夜景提示词

```text
Use case: lighting-weather
Asset type: exact dark mode counterpart for a software overview banner.
Input image 1: edit target. Keep the wide 3:1 horizontal canvas and the precise composition, everything in the same locations, the same main crane at exactly the same size. Change only the light, time of day and palette: transition the bright lake and sky into a beautiful luminous moonlit indigo night with intense ultramarine and flowing cobalt-blue hills layered in the distance. A deep navy-blue sky (#192F54) on the LEFT, gentle azure horizon reflected on the water on the right. A small crisp round pale ivory full moon where the sun is, its beautiful slender reflection on the lake, and a very few scattered pinprick stars in the upper right sky only. The origami crane must still read as WHITE lit by cool moonlight; pale luminous ivory upper folds, rich dimensional cornflower blue shadow folds. Preserve that thin curving trail. Bright and clean, no muddy tint. Entire left third almost solid, empty very dark navy (#192F54) negative space for UI. Premium, considered, minimal night landscape. No text, icons, labels, UI, or watermark.
```
