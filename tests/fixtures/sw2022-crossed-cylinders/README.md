# Perpendicular cylinders

The unmodified [C20 native and STEP pair](https://github.com/blussyya/sldprt-research-dump/tree/2ffa1943ee860ac62010624523811fef06c4d0b5/test%20files%20new/SW2022/C20_cylinders_crossed) comes from the MIT-licensed revision. Two 20 mm long, radius-5 mm cylinders intersect at right angles. The native intersection boundaries are elliptical arcs. The reference STEP encodes those arcs as rational cubic B-splines. Although the two curve descriptions represent the same mathematical arcs, their STEP imports give measurably different numerical volume properties.
