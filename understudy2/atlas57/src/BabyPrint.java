package art.understudyitstechnically.mobile;

import java.util.Arrays;
import static java.lang.Math.*;

/** Binary plate renderer. Local units scale with the short edge. */
final class BabyPrint {
    private final int[] p,g,out,sum;
    private final int w,h,u,r,t;
    private BabyPrint(int[] p,int[] gray,int w,int h,int threshold){
        this.p=p;g=gray;this.w=w;this.h=h;t=threshold;
        u=max(6,(int)round(min(w,h)/78.0));r=max(1,u/7);
        sum=PrintEngine.integral(g,w,h);out=new int[p.length];Arrays.fill(out,255);
    }
    static int[] plate(int[] pixels,int[] gray,int w,int h,int id,int threshold){
        if(id<1||id>57)throw new IllegalArgumentException("Unknown technique");
        BabyPrint b=new BabyPrint(pixels,gray,w,h,threshold);
        if(id==10)b.thin();
        else if(id==19)b.tree(0,0,w,h);
        else if(id==41||id==42)b.diffuse(id==42);
        else if(id==29)b.scan();
        else b.draw(id);
        return b.out;
    }
    private int at(int x,int y){return max(0,min(h-1,y))*w+max(0,min(w-1,x));}
    private int v(int x,int y){return g[at(x,y)];}
    private int avg(int x,int y,int k){return PrintEngine.mean(sum,w,h,max(0,min(w-1,x)),max(0,min(h-1,y)),k);}
    private static double dist(double x){return abs(x-floor(x+.5));}
    private static double noise(int x,int y){
        int z=x*0x1f1f1f1f+y*0x6a09e667+12345;z^=z>>>16;z*=0x7feb352d;z^=z>>>15;z*=0x846ca68b;z^=z>>>16;
        return (z&0x7fffffff)/2147483648.0;
    }
    private int otsu(){
        int[] hist=new int[256];long total=0;
        for(int a:g){hist[a]++;total+=a;}
        int count=0,cut=128;long low=0;double best=-1;
        for(int k=0;k<255;k++){
            count+=hist[k];low+=(long)hist[k]*k;
            if(count==0||count==g.length)continue;
            double diff=low/(double)count-(total-low)/(double)(g.length-count);
            double score=diff*diff*count*(g.length-count);
            if(score>best){best=score;cut=k+1;}
        }
        return cut;
    }
    private int delta(int a,int b){
        return max(abs((a&255)-(b&255)),max(abs(((a>>8)&255)-((b>>8)&255)),abs(((a>>16)&255)-((b>>16)&255))));
    }
    private int grad(int x,int y){
        return abs(v(x-r,y)-v(x+r,y))+abs(v(x,y-r)-v(x,y+r));
    }
    private void draw(int id){
        int gate=max(5,38-(t-128)/3),split=id==11?otsu()+t-128:t;
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int i=y*w+x,q=g[i];
            if(q==255)continue;
            int l=v(x-r,y),a=v(x+r,y),b=v(x,y-r),c=v(x,y+r);
            int dx=a-l,dy=c-b,edge=abs(dx)+abs(dy);
            int near=avg(x,y,r),far=avg(x,y,u);
            double d=max(0,min(1,(255-q+t-128)/255.0));
            double X=(x+.5)/u,Y=(y+.5)/u;
            double fx=X-floor(X)-.5,fy=Y-floor(Y)-.5;
            int col=x/u,row=y/u;
            boolean line=edge>gate&&q<=near;
            boolean ink;
            switch(id){
                case 1:{
                    int gx=2*dx+v(x+r,y-r)+v(x+r,y+r)-v(x-r,y-r)-v(x-r,y+r);
                    int gy=2*dy+v(x-r,y+r)+v(x+r,y+r)-v(x-r,y-r)-v(x+r,y-r);
                    ink=gx*gx+gy*gy>gate*gate*10;break;}
                case 2: ink=l+a+b+c-4*q>gate;break;
                case 3:{
                    int hi=max(max(l,a),max(b,c)),lo=min(min(l,a),min(b,c));
                    ink=max(hi,q)-min(lo,q)>gate*1.5;break;}
                case 4: ink=(q+3)*255<(far+3)*(205+(t-128)/3);break;
                case 5: ink=v(x+r,y+r)-v(x-r,y-r)>gate/2;break;
                case 6:{
                    int band=max(12,55-t/6);
                    ink=near/band!=avg(x+r,y,r)/band||near/band!=avg(x,y+r,r)/band;break;}
                case 7: ink=(near<t)!=(avg(x+2*r,y,r)<t)||(near<t)!=(avg(x,y+2*r,r)<t);break;
                case 8: ink=abs(near-avg(x,y,4*r))>gate*.42;break;
                case 9:{
                    int sx=abs(dx)>abs(dy)?1:0,sy=1-sx;
                    ink=edge>gate&&edge>=grad(x-sx,y-sy)&&edge>grad(x+sx,y+sy);break;}
                case 11: ink=q<split;break;
                case 12:{
                    int s=0,ss=0,k=max(1,u/2);
                    for(int yy=-2;yy<=2;yy++)for(int xx=-2;xx<=2;xx++){
                        int z=v(x+xx*k,y+yy*k);s+=z;ss+=z*z;
                    }
                    double sd=sqrt(max(0,ss/25.-s*s/625.));
                    ink=q<far*(1+.29*(sd/128-1))+(t-128)*.35;break;}
                case 13:{
                    int lo=q,hi=q;
                    for(int yy=-1;yy<=1;yy++)for(int xx=-1;xx<=1;xx++){
                        int z=v(x+xx*u,y+yy*u);lo=min(lo,z);hi=max(hi,z);
                    }
                    ink=hi-lo<gate?near<t-32:2*q<hi+lo+t-128;break;}
                case 14: ink=(q<t+35&&q-far<12&&edge<gate*2)||q<near-14;break;
                case 15: ink=abs(near-129)<t*.31||line;break;
                case 16: ink=max(delta(p[i],p[at(x+r,y)]),delta(p[i],p[at(x,y+r)]))>gate;break;
                case 17:{
                    int red=(p[i]>>16)&255,blue=p[i]&255;
                    ink=line||red-blue>gate&&q<t+46||q<t/3;break;}
                case 18:{
                    int red=(p[i]>>16)&255,blue=p[i]&255,green=(p[i]>>8)&255;
                    ink=max(red,max(green,blue))-min(red,min(green,blue))>gate*1.7||q<t/3||edge>gate*2;break;}
                case 20: ink=near<t&&!(dist(Y)<.09&&dist(X*.5+round(Y)*.5)<.32)&&!(dist(X)<.075&&dist(Y*.5+round(X)*.5)<.27);break;
                case 21: ink=dist(Y+.27*sin(3*X)+.12*sin(5*Y))<.45*d;break;
                case 22: ink=dist(X+Y)<d*.28||d>.45&&dist(X-Y)<(d-.45)*.52||line;break;
                case 23: ink=dist(X*1.7+.1*sin(2*Y))<d*.46&&dist(Y*.5+noise((int)(X*1.7+.5),42))>.08||q<t/3;break;
                case 24: case 25: case 27:{
                    double xx=X-w/(2.*u),yy=Y-h/(2.*u),radius=hypot(xx,yy);
                    double z=id==27?radius:id==24?radius*1.6-atan2(yy,xx)/(2*PI):atan2(yy,xx)*96/PI;
                    ink=dist(z)<d*.48;break;}
                case 26: ink=dist(X*.5+Y*1.4+far*.014)<d*.42||line;break;
                case 28: ink=dist(Y+.53*cos(2*X))<d*.25||dist(Y-.53*cos(2*X))<d*.25||q<t/4;break;
                case 30: ink=dist(((col+row)%2==0?X:Y)*3)<d*.48&&max(abs(fx),abs(fy))<.47;break;
                case 31: ink=glass(X*.52,Y*.52,t)||line||near<t*.47;break;
                case 32:{
                    int sign=fx>fy?1:-1;
                    int tone=avg(min(w-1,col*u+u/2+sign*u/5),min(h-1,row*u+u/2-sign*u/5),max(1,u/5));
                    ink=tone<t||abs(fx-fy)<.052&&tone<t+85;break;}
                case 33:{
                    double hx=dist(X+row*.5),hy=abs(fy);
                    ink=max(hx,hx*.5+hy*.866)<.47*sqrt(d);break;}
                case 34: ink=abs(abs(fx)-abs(fy))<.04+.23*d&&max(abs(fx),abs(fy))<.47*sqrt(d);break;
                case 35:{
                    int n=(int)(d*6.999);
                    ink=(n%2==1&&fx*fx+fy*fy<.016)||(n>=2&&(n>=4||fx*fy>0)&&hypot(abs(fx)-.27,abs(fy)-.27)<.125)
                       ||n==6&&hypot(abs(fx)-.27,fy)<.125;break;}
                case 36:{
                    int glyph=GLYPHS[(int)(d*(GLYPHS.length-.001))];
                    int ix=(int)((fx+.5)*4),iy=(int)((fy+.5)*6);
                    ink=ix<3&&iy<5&&(glyph&(1<<(iy*3+ix)))!=0;break;}
                case 37: ink=dist(X*.5+row*.5)<.47*sqrt(d)&&abs(fy)<.43*sqrt(d);break;
                case 38:{
                    double tx=avg(min(w-1,col*u+u/2),min(h-1,row*u+u/2),u/2)>128?fx:-fx;
                    ink=abs(min(hypot(tx+.5,fy+.5),hypot(tx-.5,fy-.5))-.5)<d*.28;break;}
                case 39: ink=abs(fx)+abs(fy)<sqrt(d)*.72;break;
                case 40:{
                    int xx=min(w-1,col*u+u/2),yy=min(h-1,row*u+u/2);
                    double angle=atan2(v(xx,yy+r)-v(xx,yy-r),v(xx+r,yy)-v(xx-r,yy));
                    ink=abs(fx*cos(angle)+fy*sin(angle))<d*.39&&fx*fx+fy*fy<.22;break;}
                case 43: ink=noise(x,y)<d*d;break;
                case 44: ink=cos(7*(X-Y))+cos(7*(X+Y))>2-4*d;break;
                case 45: ink=near<t-46||dist(X+Y)<.20&&v(x-2*r,y)<t+40||dist(X-Y)<.12&&v(x+2*r,y-r)<t;break;
                case 46: ink=abs(hypot(fx,fy)-.29)<.22*d;break;
                case 47: ink=d>.5?noise(x/2,y/2)<.5+d*.46:noise(x,y)<d*.4;break;
                case 48: ink=pow(abs(fx),.55)+pow(abs(fy),.55)<.98*sqrt(d);break;
                case 49: ink=abs(fx+.2*fy+.25*(noise(col,row)-.5))<(.5+fy)*d*.48&&abs(fy)<.46;break;
                case 50:{int pitch=max(3,u/2);double ax=dist(x/(double)pitch),ay=dist(y/(double)pitch);ink=ax*ax+ay*ay<(edge>gate?.085:d*d*.035)||q<t/5;break;}
                case 51:{
                    double xx=X*.25-floor(X*.25)-.5,yy=Y*.25-floor(Y*.25)-.5,rad=hypot(xx,yy);
                    ink=line||abs(far-near)>26&&abs(far-near)<34||
                        d>.48&&rad<.48&&dist(4*rad-atan2(yy,xx)/(2*PI))<.085||q<t/3;break;}
                case 52:{
                    double wave=min(dist(hypot(dist(X*.25),dist(Y*.35))*6),dist(hypot(dist(X*.25+.5),dist(Y*.35+.5))*6));
                    ink=near<t*.54||edge>gate*1.5||d>.42&&wave<.08;break;}
                case 53: ink=gradWide(x,y)>gate*1.75||near<t*.55||far-q>10&&dist(X+Y*.37)<.34*d;break;
                case 54: ink=q<t*.58||line||q<t+48&&hypot(fx,fy)<.32;break;
                case 55: ink=line||near<t*.43||d>.4&&abs(hypot(abs(fx)+.5,fy-.45)-1)<d*.10;break;
                case 56: ink=line||q<t/3||d>.39&&dist(atan2(fx,fy+.5)*3.5)<d*.28&&abs(fx)+floor((.5-fy)*4)*.10<.64;break;
                case 57:{
                    int m=min(min(x,w-1-x),min(y,h-1-y));
                    ink=m<u?m>u/3&&(m<u*.6||hypot(fx,fy)>.28):line||q<t*.45||dist(Y*1.6+.22*X)<d*.37;break;}
                default:throw new IllegalArgumentException();
            }
            if(ink)out[i]=0;
        }
    }
    private int gradWide(int x,int y){return abs(v(x-2*r,y)-v(x+2*r,y))+abs(v(x,y-2*r)-v(x,y+2*r));}
    private static final int[] GLYPHS={0,1<<13,7<<6,0b010010111010010,0b111001111100111,0b101101111101101,0b111101101101111,0b111111111111111};
    private boolean glass(double x,double y,int threshold){
        double best=99,next=99;int tone=255;
        for(int j=(int)y-1;j<=(int)y+1;j++)for(int i=(int)x-1;i<=(int)x+1;i++){
            double sx=i+.15+.7*noise(i,j),sy=j+.15+.7*noise(j+51,i);
            double d=(sx-x)*(sx-x)+(sy-y)*(sy-y);
            if(d<best){next=best;best=d;tone=v((int)(sx*u/.52),(int)(sy*u/.52));}
            else if(d<next)next=d;
        }
        return next-best<.03+.19*max(0,min(1,(255-tone+threshold-128)/255.0));
    }
    private void scan(){
        for(int y=0;y<h;y+=u){
            int last=-1;
            for(int x=0;x<w;x++){
                double dark=max(0,min(1,(255-avg(x,y,r)+t-128)/255.));
                int z=y+(int)(u*(1-dark));
                if(last<0)last=z;
                if(dark>.04)for(int j=min(last,z);j<min(h,max(last,z)+1+(int)(dark*u*.31));j++)
                    if(v(x,j)!=255)out[j*w+x]=0;
                last=z;
            }
        }
    }
    private void tree(int x,int y,int width,int height){
        if(width==0||height==0)return;
        int lo=255,hi=0;long total=0;
        for(int j=y;j<y+height;j++)for(int i=x;i<x+width;i++){
            int z=g[j*w+i];lo=min(lo,z);hi=max(hi,z);total+=z;
        }
        if(min(width,height)>u/2&&hi-lo>52){
            int a=width/2,b=height/2;
            tree(x,y,a,b);tree(x+a,y,width-a,b);tree(x,y+b,a,height-b);tree(x+a,y+b,width-a,height-b);
        }else{
            int mean=(int)(total/(width*height));
            for(int j=y;j<y+height;j++)for(int i=x;i<x+width;i++)
                if(mean<t||mean<224&&(j==y||i==x))out[j*w+i]=0;
        }
    }
    private void diffuse(boolean atkinson){
        float[] err=new float[g.length];
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            int i=y*w+x;
            if(g[i]==255)continue;
            float a=g[i]+err[i];
            out[i]=a<t?0:255;
            float e=(a-out[i])/(atkinson?8:16);
            if(x+1<w)err[i+1]+=atkinson?e:7*e;
            if(atkinson&&x+2<w)err[i+2]+=e;
            if(y+1<h){
                if(x>0)err[i+w-1]+=atkinson?e:3*e;
                err[i+w]+=atkinson?e:5*e;
                if(x+1<w)err[i+w+1]+=e;
            }
            if(atkinson&&y+2<h)err[i+2*w]+=e;
        }
    }
    // Zhang-Suen two-pass thinning. Bound iterations for very large solid regions.
    private void thin(){
        int[] ring={-w,-w+1,1,w+1,w,w-1,-1,-w-1,-w};
        byte[] mask=new byte[g.length];int[] remove=new int[g.length];
        for(int i=0;i<g.length;i++)if(g[i]<t && g[i]+5<avg(i%w,i/w,u))mask[i]=1;
        for(int pass=0;pass<min(48,2*u);pass++){
            int changes=0;
            for(int k=0;k<2;k++){
                int n=0;
                for(int y=1;y<h-1;y++)for(int x=1;x<w-1;x++){
                    int i=y*w+x;if(mask[i]==0)continue;
                    int ones=0,rises=0;
                    for(int j=0;j<8;j++){
                        ones+=mask[i+ring[j]];
                        if(mask[i+ring[j]]<mask[i+ring[j+1]])rises++;
                    }
                    if(ones<2||ones>6||rises!=1)continue;
                    int a=mask[i-w],b=mask[i+1],c=mask[i+w],d=mask[i-1];
                    if(k==0?a*b*c+b*c*d==0:a*b*d+a*c*d==0)remove[n++]=i;
                }
                for(int j=0;j<n;j++)mask[remove[j]]=0;
                changes+=n;
            }
            if(changes==0)break;
        }
        for(int i=0;i<g.length;i++)if(mask[i]!=0)out[i]=0;
    }
}
