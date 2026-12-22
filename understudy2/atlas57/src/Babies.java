package art.understudyitstechnically.mobile;

import java.util.*;

/** The 57 Babies collection. IDs are permanent project data. Never reorder. */
public final class Babies {
    private Babies(){}
    public static final class Technique {
        public final int number;
        public final String name,family,caption;
        Technique(int id,String group,String spec){
            number=id;family=group;
            int split=spec.indexOf('|');
            name=spec.substring(0,split);caption=spec.substring(split+1);
        }
        public String code(){return String.format(Locale.ROOT,"B%02d",number);}
        public String filename(){return code()+"-"+name.replace(' ','-')+".png";}
        public boolean matches(String text){
            String fields=(code()+" "+name+" "+caption+" "+family).toLowerCase(Locale.ROOT);
            for(String term:text.trim().toLowerCase(Locale.ROOT).split("\\s+"))if(!fields.contains(term))return false;
            return true;
        }
    }
    private static void group(List<Technique> list,String family,String... specs){
        for(String s:specs)list.add(new Technique(list.size()+1,family,s));
    }
    public static final List<Technique> ALL=build();
    private static List<Technique> build(){
        List<Technique> a=new ArrayList<>();
        group(a,"Linework",
            "Brush outline|Weighted Sobel contours",
            "Etching needle|Laplacian dark ridges",
            "Broad nib|Local maximum minus minimum",
            "Pencil rub|Color dodge against blurred paper",
            "Emboss|Directional relief lighting",
            "Topography|Boundaries between tonal steps",
            "Silhouette rim|Outline only the shadow mass",
            "Focus bands|Difference of two blur scales",
            "Silk line|Suppress weaker adjacent gradients",
            "Wireframe|Thin shadow shapes to centerlines");
        group(a,"Cut paper",
            "Notan|Otsu global ink split",
            "Manuscript|Sauvola local variance",
            "Local cut|Local range midpoint",
            "Scratchboard|Carve highlight strokes through black",
            "Solar print|Isolate a middle tone band",
            "Color seams|Trace RGB transitions",
            "Warm plate|Separate warm pigments and contours",
            "Chroma keyline|Saturation brush with black accents",
            "Quadtree|Subdivide tiles at high contrast",
            "Paper bridges|Leave staggered gaps across dark areas");
        group(a,"Engraving",
            "Banknote|Wavy variable width stripes",
            "Crosshatch|Build diagonal layers in shadows",
            "Scratch hatch|Broken vertical gouges",
            "Spiral record|One continuous modulated spiral path",
            "Sunburst|Radiating spokes from the center",
            "Contour flow|Bend lines along tonal changes",
            "Ripple|Concentric engraving rings",
            "Guilloche|Interlocking sinusoidal ribbons",
            "Seismograph|Displace scan lines by brightness",
            "Basket weave|Alternate over and under bands");
        group(a,"Mosaic",
            "Leadlight|Stained glass with irregular lead seams",
            "Low poly|Split each tile into shaded triangles",
            "Honeycomb|Staggered hexagonal cells",
            "Cross stitch|Build tone from embroidered crosses",
            "Dice print|Place one to six pips by tone",
            "News type|Build shadows from tiny letterforms",
            "Brickwork|Offset blocks with white mortar",
            "Truchet|Turn quarter circles by local contrast",
            "Woven diamonds|Grow tilted lozenges",
            "Patchwork|Orient stitches along local edges");
        group(a,"Printmaking",
            "Error diffusion|Floyd–Steinberg ink distribution",
            "Atkinson|Sparse six-neighbor diffusion",
            "Mezzotint|Seeded grain on white paper",
            "Cluster screen|Ordered clusters at 45 degrees",
            "Riso layers|Offset two independent ink plates",
            "Ring punch|Variable width annular marks",
            "Salt and pepper|Reverse flecks in deep shadows",
            "Halftone stars|Four-point stars grow with tone",
            "Rain print|Seeded tapered ink drops",
            "Stipple paths|Dots collect along contours");
        group(a,"Illustration",
            "Nouveau|Flowing double contours and vine curls",
            "Ukiyo-e|Woodblock shadows with wave scallops",
            "Tattoo flash|Heavy outlines with whip shading",
            "Comic panel|Solid blacks and screened midtones",
            "Gothic arch|Pointed arches in dark fills",
            "Art Deco|Stepped fans and geometric rays",
            "Vintage stamp|Engraved hatch with a perforated rim");
        return Collections.unmodifiableList(a);
    }
}
