package art.understudyitstechnically.mobile;

import static art.understudyitstechnically.mobile.PrintEngine.Mode;

/** New filters work in luminance space, before line weight and inversion. */
public final class StudioFilters {
    private StudioFilters(){}
    public static boolean supports(Mode m){
        return m==Mode.PORTRAIT||m==Mode.WOODCUT||m==Mode.DRYPOINT||m==Mode.HALFTONE||m==Mode.POINTILLISM;
    }
    static int[] apply(int[] g,int w,int h,Mode mode,int threshold,int shadow,int scale){
        int[] out=new int[g.length];
        if(mode==Mode.HALFTONE||mode==Mode.POINTILLISM){
            dots(g,out,w,h,threshold,shadow,scale,mode==Mode.POINTILLISM);
            return out;
        }
        int[] sums=PrintEngine.integral(g,w,h);
        int radius=Math.max(1,Math.round(Math.min(w,h)*scale/2000f));
        int broad=Math.max(5,radius*7);
        int edgeGate=Math.max(3,31-threshold/7);
        int floor=shadow*2;
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int i=y*w+x,v=g[i];
            int near=PrintEngine.mean(sums,w,h,x,y,radius);
            int far=PrintEngine.mean(sums,w,h,x,y,broad);
            int valley=near-v,relief=far-near;
            int l=g[y*w+Math.max(0,x-radius)],r=g[y*w+Math.min(w-1,x+radius)];
            int t=g[Math.max(0,y-radius)*w+x],b=g[Math.min(h-1,y+radius)*w+x];
            int edge=Math.max(Math.abs(l-r),Math.abs(t-b));
            boolean ink;
            if(mode==Mode.PORTRAIT){
                // Keep the dark side of transitions. Open highlights within solid shadows.
                boolean line=valley>=edgeGate || (edge>edgeGate*3 && valley>edgeGate/3);
                boolean dark=v<floor && v-far<edgeGate && (v<floor*0.65 || v<near-3 || v<far*0.62);
                ink=dark||line||(relief>edgeGate*2&&v<near-3&&near<floor+55) || (edge>edgeGate*2 && valley>=3 && v<far);
            }else if(mode==Mode.WOODCUT){
                int band=(threshold*2+floor)/3;
                ink=near<band && valley>=-edgeGate || relief>edgeGate*2 && valley>=0 || valley>edgeGate*2;
            }else{
                // High-pass linework with a separate deep-black floor.
                ink=v<floor/2 || valley>=edgeGate || (edge>edgeGate*4 && v<near && v<far);
            }
            out[i]=ink&&v!=255?0:255;
        }
        return out;
    }
    private static void dots(int[] g,int[] out,int w,int h,int threshold,int shadow,int scale,boolean jitter){
        java.util.Arrays.fill(out,255);
        int step=Math.max(3,Math.round(Math.min(w,h)*scale/850f));
        for(int top=0;top<h;top+=step)for(int left=0;left<w;left+=step){
            int bottom=Math.min(h,top+step),right=Math.min(w,left+step);
            int sum=0;
            for(int y=top;y<bottom;y++)for(int x=left;x<right;x++)sum+=255-g[y*w+x];
            float darkness=sum/(255f*(bottom-top)*(right-left));
            if(darkness==0)continue;
            int key=(left*73856093)^(top*19349663)^0x25dcb963;
            key^=key>>>16;key*=0x45d9f3b;key^=key>>>16;
            float amount=Math.min(1f,darkness*(threshold+32)/160f);
            float cx=(left+right)*.5f,cy=(top+bottom)*.5f;
            if(jitter){
                if((key&255)/256f>=amount)continue;
                cx+=(((key>>>8)&255)/255f-.5f)*(right-left)*.48f;
                cy+=(((key>>>16)&255)/255f-.5f)*(bottom-top)*.48f;
            }
            float d=Math.min(bottom-top,right-left);
            float rad=jitter?Math.max(.75f,d*(.13f+shadow*.0025f)):
                d*(.4f+shadow*.003f)*(float)Math.sqrt(amount);
            for(int y=top;y<bottom;y++)for(int x=left;x<right;x++){
                float dx=x+.5f-cx,dy=y+.5f-cy;
                if(dx*dx+dy*dy<=rad*rad)out[y*w+x]=0;
            }
        }
    }
    /** Preserve soft grayscale as opacity, with an explicit foreground color. */
    public static void transparentInk(int[] pixels,boolean inverted,int rgb){
        for(int i=0;i<pixels.length;i++){
            int gray=PrintEngine.luminance(pixels[i]);
            int alpha=inverted?gray:255-gray;
            pixels[i]=alpha==0?0:(alpha<<24)|(rgb&0xffffff);
        }
    }
}
