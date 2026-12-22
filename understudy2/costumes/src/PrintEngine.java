package art.understudyitstechnically.mobile;

/** Pure JVM image algorithms. Black ink on opaque white paper. No neural inference. */
public final class PrintEngine {
    private PrintEngine() {}
    public enum Mode { GLOBAL, ADAPTIVE, CONTOUR, HYBRID, STIPPLE, GRAYSCALE, STROKENET, PORTRAIT, WOODCUT, DRYPOINT, HALFTONE, POINTILLISM }
    public static int luminance(int argb) {
        int a = argb >>> 24, r = (argb >>> 16) & 255, g = (argb >>> 8) & 255, b = argb & 255;
        int y = (299*r + 587*g + 114*b + 500)/1000;
        return (y*a + 255*(255-a) + 127)/255;
    }
    private static int clamp(int x) { return Math.min(255, Math.max(0,x)); }
    private static void validate(int[] p, int w, int h) {
        if(w < 1 || h < 1 || (long)w*h != p.length) throw new IllegalArgumentException("Invalid image shape");
    }
    static int tone(int value, int brightness, int contrast) {
        return clamp((int)Math.round((value-128)*(contrast/100.0)+128+brightness));
    }
    public static int[] render(int[] pixels, int w, int h, Mode mode, int threshold,
                               int brightness, int contrast, int thickness, boolean smooth, boolean invert) {
        return render(pixels,w,h,mode,threshold,brightness,contrast,thickness,smooth,invert,32,7);
    }
    public static int[] render(int[] pixels,int w,int h,Mode mode,int threshold,int brightness,
                               int contrast,int thickness,boolean smooth,boolean invert,int shadow,int scale){
        return render(pixels,w,h,mode,threshold,brightness,contrast,thickness,smooth,invert,shadow,scale,0);
    }
    public static int[] render(int[] pixels,int w,int h,Mode mode,int threshold,int brightness,
                               int contrast,int thickness,boolean smooth,boolean invert,int shadow,int scale,int technique){
        validate(pixels,w,h);
        if(shadow<0||shadow>100||scale<2||scale>24)throw new IllegalArgumentException("Invalid filter settings");
        if (mode == null || threshold < 0 || threshold > 255 || brightness < -100 || brightness > 100 ||
            contrast < 25 || contrast > 250 || thickness < -3 || thickness > 3)
            throw new IllegalArgumentException("Invalid edit settings");
        int[] gray = new int[pixels.length];
        for (int i=0;i<gray.length;i++) gray[i]=(pixels[i]>>>24)==0 ? 255 : tone(luminance(pixels[i]),brightness,contrast);
        if (smooth) gray=blur(gray,w,h);
        int[] sums = technique==0 && (mode==Mode.ADAPTIVE || mode==Mode.HYBRID)? integral(gray,w,h):null;
        int radius=Math.max(3, Math.min(w,h)/30);
        int[] out;
        if(technique!=0){out=BabyPrint.plate(pixels,gray,w,h,technique,threshold);}
        else if(StudioFilters.supports(mode)){
            out=StudioFilters.apply(gray,w,h,mode,threshold,shadow,scale);
        }else{
        out=new int[gray.length];
        for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
            int i=y*w+x, v=gray[i], edge=0;
            if(mode==Mode.CONTOUR || mode==Mode.HYBRID || mode==Mode.STROKENET) {
                int l=gray[y*w+Math.max(0,x-1)], r=gray[y*w+Math.min(w-1,x+1)];
                int t=gray[Math.max(0,y-1)*w+x], b=gray[Math.min(h-1,y+1)*w+x];
                edge=Math.abs(l-r)+Math.abs(t-b);
                if(mode==Mode.STROKENET){out[i]=v<255 && StrokeNet.score(v,l,r,t,b)>(128-threshold)*.06f?0:255;continue;}
            }
            boolean ink=false;
            switch(mode) {
                case GLOBAL: ink=v<threshold; break;
                case ADAPTIVE:
                case HYBRID:
                    int mean=mean(sums,w,h,x,y,radius);
                    // Local contrast, with a dark-shadow floor to avoid losing solid features.
                    int offset=Math.max(1,20+(128-threshold)/6);
                    ink=v<Math.max(threshold/3,mean-offset);
                    if(mode==Mode.HYBRID) ink=ink||edge>Math.max(18,110-threshold/2);
                    break;
                case CONTOUR: ink=edge>Math.max(18,150-threshold/2); break;
                case STIPPLE:
                    // A stable 4x4 regularly spaced dot screen; no random per-render movement.
                    int[] bayer=BAYER;
                    ink=(255-v) > bayer[(y&3)*4+(x&3)]*16 + (128-threshold)/2;
                    if(v==255) ink=false;
                    break;
                case GRAYSCALE: out[i]=v; continue;
            }
            out[i]=ink?0:255;
        }
        }
        // Apply line weight before inversion: positive values always grow black artwork.
        if(mode!=Mode.GRAYSCALE) for(int k=0;k<Math.abs(thickness);k++) out=morph(out,w,h,thickness>0);
        for(int i=0;i<out.length;i++) {
            int value=(pixels[i]>>>24)==0?255:out[i];
            int v=invert?255-value:value;
            out[i]=0xff000000 | (v<<16) | (v<<8) | v;
        }
        return out;
    }
    private static final int[] BAYER={0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5};
    private static int[] blur(int[] in,int w,int h) {
        int[] a=new int[in.length];
        for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
            int l=in[y*w+Math.max(0,x-1)], r=in[y*w+Math.min(w-1,x+1)];
            int t=in[Math.max(0,y-1)*w+x], b=in[Math.min(h-1,y+1)*w+x];
            a[y*w+x]=(4*in[y*w+x]+l+r+t+b+4)/8;
        }
        return a;
    }
    private static int[] morph(int[] in,int w,int h,boolean grow) {
        int[] a=new int[in.length];
        for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
            int v=in[y*w+x];
            for(int dy=-1;dy<=1;dy++) for(int dx=-1;dx<=1;dx++) {
                if(Math.abs(dx)+Math.abs(dy)!=1) continue;
                int nx=x+dx, ny=y+dy;
                int other=(nx<0||nx>=w||ny<0||ny>=h)?255:in[ny*w+nx];
                v=grow?Math.min(v,other):Math.max(v,other);
            }
            a[y*w+x]=v;
        }
        return a;
    }
    static int[] integral(int[] a,int w,int h){
        if(a.length>Integer.MAX_VALUE/255)throw new IllegalArgumentException("Image too large");
        int stride=w+1; int[] s=new int[(w+1)*(h+1)];
        for(int y=1;y<=h;y++){ int row=0; for(int x=1;x<=w;x++){
            row+=a[(y-1)*w+x-1]; s[y*stride+x]=s[(y-1)*stride+x]+row;
        }}
        return s;
    }
    static int mean(int[] s,int w,int h,int x,int y,int r) {
        int x1=Math.max(0,x-r), y1=Math.max(0,y-r), x2=Math.min(w,x+r+1), y2=Math.min(h,y+r+1), k=w+1;
        return (int)((s[y2*k+x2]-s[y1*k+x2]-s[y2*k+x1]+s[y1*k+x1])/((x2-x1)*(y2-y1)));
    }
    public static final class Report {
        public final double purity, coverage, bounds, density;
        public final boolean blank;
        public final String verdict;
        public final String[] notes;
        Report(double purity,double coverage,double bounds,double density,boolean blank,String verdict,String[] notes){
            this.purity=purity;this.coverage=coverage;this.bounds=bounds;this.density=density;
            this.blank=blank;this.verdict=verdict;this.notes=notes;
        }
    }
    public static Report inspect(int[] p,int w,int h, boolean inverted) {
        validate(p,w,h);
        // Both contrast polarities supported. Invert only the interpretation of ink.
        int pure=0, dark=0, left=w,right=-1,top=h,bottom=-1;
        long changes=0,edges=0;
        boolean[] ink=new boolean[p.length];
        for(int i=0;i<p.length;i++){
            int v=luminance(p[i]);
            if(v<=15||v>=240)pure++;
            if(inverted) v=255-v;
            if((ink[i]=v<128)){
                dark++; int x=i%w,y=i/w;
                left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);bottom=Math.max(bottom,y);
            }
        }
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int i=y*w+x;
            if(x+1<w){edges++;if(ink[i]!=ink[i+1])changes++;}
            if(y+1<h){edges++;if(ink[i]!=ink[i+w])changes++;}
        }
        double coverage=100.0*dark/p.length, purity=100.0*pure/p.length, density=edges==0?0:100.0*changes/edges;
        double bounds=dark==0?0:100.0*(right-left+1)*(bottom-top+1)/p.length;
        boolean blank=dark==0||dark==p.length;
        java.util.ArrayList<String> notes=new java.util.ArrayList<>();
        String verdict;
        if(blank){notes.add("No usable foreground/background separation.");verdict="Not ready for the stage.";}
        else {
            if(purity<90)notes.add("Intermediate tones detected. Choose a binary mode if you need a two-tone stencil.");
            if(coverage<2)notes.add("Very little ink. Inspect fine details before printing.");
            if(coverage>75)notes.add("Heavy ink coverage. Consider opening shadows.");
            if(bounds<10)notes.add("Artwork occupies a small area of the canvas.");
            if(density>18)notes.add("Dense edge changes. Try smoothing or simplify detail.");
            if(coverage<0.5||coverage>98)verdict="Back to rehearsal.";
            else if(purity<60)verdict="An artistic choice, apparently.";
            else if(notes.size()>1)verdict="Back to rehearsal.";
            else if(notes.size()==1)verdict="A promising performance.";
            else verdict="Standing ovation.";
        }
        return new Report(purity,coverage,bounds,density,blank,verdict,notes.toArray(new String[0]));
    }
    /** Fit an image inside a landscape or portrait paper rectangle, in PDF points. */
    public static float[] fit(int imageW,int imageH,float pageW,float pageH,float margin){
        if(imageW<=0||imageH<=0||!Float.isFinite(pageW)||!Float.isFinite(pageH)||!Float.isFinite(margin)||
           margin<0||pageW<=2*margin||pageH<=2*margin)throw new IllegalArgumentException("Invalid print geometry");
        float scale=Math.min((pageW-2*margin)/imageW,(pageH-2*margin)/imageH);
        float w=imageW*scale,h=imageH*scale;
        return new float[]{(pageW-w)/2,(pageH-h)/2,(pageW+w)/2,(pageH+h)/2};
    }
}
