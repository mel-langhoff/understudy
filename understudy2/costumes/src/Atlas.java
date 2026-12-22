package art.understudyitstechnically.mobile;
import java.awt.*;
import java.awt.image.BufferedImage;
import java.io.*;
import static java.lang.Math.*;

/** One private worker per open atlas. RGB bytes on stdin/stdout, no disk or network. */
public final class Atlas {
    final int w,h,u;
    final int[] p,g,s;
    Atlas(int width,int height,byte[] rgb){
        w=width; h=height; u=max(2,min(w,h)/90);
        p=new int[w*h];g=new int[w*h];
        for(int i=0,j=0;i<p.length;i++,j+=3){
            p[i]=0xff000000|(rgb[j]&255)<<16|(rgb[j+1]&255)<<8|(rgb[j+2]&255);
            g[i]=PrintEngine.luminance(p[i]);
        }
        s=PrintEngine.integral(g,w,h);
    }
    int idx(int x,int y){return max(0,min(h-1,y))*w+max(0,min(w-1,x));}
    static int clip(int n){return max(0,min(255,n));}
    static int mix(int a,int b,int n){
        n=clip(n);int m=255-n;
        return ((((a>>16&255)*m+(b>>16&255)*n)/255)<<16)|
            ((((a>>8&255)*m+(b>>8&255)*n)/255)<<8)|(((a&255)*m+(b&255)*n)/255);
    }
    static int grit(int x,int y){
        int k=x*391937+y*134775813;k^=k>>>15;k*=0x7feb352d;return k>>>24;
    }
    int[] plate(int n){
        return PrintEngine.render(p,w,h,PrintEngine.Mode.GLOBAL,128,0,100,0,true,false,32,7,n);
    }
    int[] draw(int n){
        if(n<0)return plate(-n);
        int guide=switch(n){
            case 6->23;case 7->28;case 8->43;case 11->9;case 12->1;case 14->14;
            case 22->20;case 23->21;case 25->2;case 30->44;case 36->6;case 39->10;
            case 40->26;case 41->22;case 43->31;case 45->50;case 50->24;case 56->42;
            default->0;
        };
        int[] stencil=guide==0?null:plate(guide);
        int[] out=new int[p.length];
        int paper=0xfff4db,ink=0x182e2a,gold=0xf5be50,red=0xb43223;
        int k=max(1,u/4);
        for(int y=0,i=0;y<h;y++)for(int x=0;x<w;x++,i++){
            int q=g[i],a=PrintEngine.mean(s,w,h,x,y,k),b=PrintEngine.mean(s,w,h,x,y,u*2);
            int grad=abs(g[idx(x+k,y)]-g[idx(x-k,y)])+abs(g[idx(x,y+k)]-g[idx(x,y-k)]);
            boolean line=grad>64&&q<=a||b-q>35,mark=guide!=0&&(stencil[i]&255)==0;
            int grain=grit(x,y),shade=clip(q+(q-b)*2+28),v=p[i]&0xffffff;
            int X=x/u,Y=y/u, jitter=grit(X,Y);
            int block=u*(n==49?5:n==43?3:2);
            int tx=x/block,ty=y/block;
            int tile=p[idx(tx*block+block/2,ty*block+block/2)]&0xffffff;
            int warm=mix(0x402019,paper,shade);
            double dx=(x-w*.5)/w,dy=(y-h*.48)/h;
            int c=switch(n){
                case 1 -> line?ink:mix(v,a<70?0x183726:a<140?0xc47732:0xffdb86,145);
                case 2 -> shade<107?0:0xffffff;
                case 3 -> mix(0,0xffffff,(shade/52)*63);
                case 4 -> line||a<49?0:0xffffff;
                case 5 -> mix(line?0x715448:mix(v,paper,65),paper,grain/5);
                case 6 -> mark?0x24130d:paper;
                case 7 -> mark?0x5c331e:mix(warm,paper,178);
                case 8 -> mark?0x212124:0xffffff;
                case 9 -> line?0x704225:mix(warm,paper,(Y%7==0&&y%u==0)?22:93);
                case 10 -> mix(0x282639,0xffffff,244+(q-b)*5-grain/10);
                case 11,12,22,30,36,39,40,41,50,56 -> mark?0:0xffffff;
                case 13 -> mix(0x060509,0xffffff,(int)(2.2*q-90-300*(dx*dx+dy*dy)));
                case 14 -> mark?0x121315:0xfbf4dd;
                case 15 -> line?0xffffff:x%(u*4)==0||y%(u*4)==0?0x5aacdd:mix(0x00528b,0x1593ce,q);
                case 16 -> line||a<49?0x19152a:((x%u-u/2)*(x%u-u/2)+(y%u-u/2)*(y%u-u/2))<u*u*.09?0xe71c71:a<125?0xffad00:0xffed84;
                case 17 -> line||q<50?0x16112a:mix(warm,v,95);
                case 18 -> mix(0x101012,0xffffff,q);
                case 19 -> b<110?0:0xffffff;
                case 20 -> line?0x370455:Color.HSBtoRGB((float)(q*.009+dx+dy),.89f,.99f);
                case 21 -> mix(0x062731,0xb3fffa,grad*2+q/4);
                case 23 -> mark?0x204733:0xd4ebcb;
                case 24 -> mix(0x100e10,0xf8e4c2,grain<q?max(0,q*2-120):10);
                case 25 -> mark||b-q>20&&grain<180?0x372820:0xfffbf0;
                case 26 -> line?ink:a<70?0x263f52:a<117?0x668d93:a<167?0xdd8656:paper;
                case 27 -> mix(0x231c17,0xe8a54e,grad*2+grain/5);
                case 28 -> mix((v&0xe0e0e0),paper,min(220,grain/3+((y+grit(X,0)/7)%(u*10)<k?115:0)));
                case 29 -> line||a<65?0x46201c:a<135?red:paper;
                case 31 -> q<74?0x034455:g[idx(x+k,y-k)]<130?0x079493:a<188?0xf38225:paper;
                case 32 -> mix(p[idx(x+(jitter%5-2)*u/2,y)],jitter<100?red:paper,grain/3);
                case 33 -> line?0x121020:mix(0x22152d,Color.HSBtoRGB((float)(dx+dy+.15*sin(y/(double)u)),1f,1f),shade+grain/4);
                case 34 -> mix(mix(0x213660,paper,q*2+grain/4),0xf04f45,200-g[idx(x+2*k,y+k)]+grain/5);
                case 35 -> mix(0x211035,0xff98b2,q+(int)(16*cos(450*hypot(dx,dy))));
                case 37 -> mix(0x080707,0xffffff,grad+(a-q)*8+grain/12);
                case 38 -> mix(0x481805,0xffcf83,shade+(int)(10*sin(y*.8+sin(x*.03)))-grain/14);
                case 42 -> line||a>=118?0:0xffffff;
                case 43 -> mark?0x110f23:mix(tile,Color.HSBtoRGB(grit(tx,ty)/255f,.92f,.99f),115);
                case 44 -> x%block<k||y%block<k?0xf5cd98:mix(tile,0xb36730,45);
                case 45 -> mark?0x2b160e:mix(warm,paper,100);
                case 46 -> line?gold:mix(0x101b49,0xf9c266,shade);
                case 47 -> line?0x491412:mix(v,0xffab48,80);
                case 48 -> line?0x080e16:mix(0x19181b,gold,a/42*46);
                case 49 -> mix(tile,p[idx(tx*block+(x%block>y%block?block:0),ty*block+(x%block>y%block?0:block))],165);
                case 51 -> 0xfffdf5;
                case 52 -> (p[idx(x+(grit(Y,0)%7-3)*k,y)]&0xff0000)|(v&0xff00)|(p[idx(x-u,y)]&255);
                case 53 -> shade+grain/3<155?0:0xffffff;
                case 54 -> mix(0x161621,0xffffff,(int)(1.8*a)-75+(grain-128)/4);
                case 55 -> mix(0x011220,0x8ff9f9,255-q);
                case 57 -> mix(0xffffff,0x223344,60-q/3);
                default -> throw new IllegalArgumentException();
            };
            out[i]=c;
        }
        BufferedImage im=new BufferedImage(w,h,BufferedImage.TYPE_INT_RGB);
        im.setRGB(0,0,w,h,out,0,w);
        Graphics2D pen=im.createGraphics();
        pen.setRenderingHint(RenderingHints.KEY_ANTIALIASING,RenderingHints.VALUE_ANTIALIAS_ON);
        pen.setStroke(new BasicStroke(k));
        if(n==51){
            pen.setColor(Color.BLACK);pen.setFont(new Font("Monospaced",Font.BOLD,u*2));
            for(int y=0;y<h;y+=u*2)for(int x=0;x<w;x+=u)
                pen.drawString(String.valueOf("@%#8+=:. ".charAt(g[idx(x,y)]*9/256)),x,y+u*2);
        }
        if(n==57){
            pen.setColor(new Color(10,16,25,95));
            for(int i=0;i<26000;i++){
                int x=(grit(i,3)*256+grit(i,11))*w/65536,y=(grit(4,i)*256+grit(97,i))*h/65536;
                int x2=x+(grit(i,9)-128)*u/13,y2=y+(grit(5,i)-128)*u/13;
                if(g[idx(x,y)]<115&&g[idx(x2,y2)]<115&&g[idx((x+x2)/2,(y+y2)/2)]<125)pen.drawLine(x,y,x2,y2);
            }
        }
        if(n==54||n==20)for(int x=u;x<w;x+=2*u){
            for(int y=h-1;y>0;y--)if(g[idx(x,y)]<64){
                pen.setColor(new Color(out[idx(x,y)]));pen.drawLine(x,y,x,y+grit(x,4)*u/16);break;
            }
        }
        if(n==1||n==46||n==47||n==48){
            double unit=min(w,h)/100.;
            pen.setColor(new Color(0x132f2c));pen.setStroke(new BasicStroke((float)unit*3));
            pen.drawRect(0,0,w-1,h-1);
            pen.setColor(new Color(gold));pen.setStroke(new BasicStroke((float)unit*.5f));
            pen.drawRect((int)unit,(int)unit,w-(int)unit*2,h-(int)unit*2);
            for(int side=0;side<4;side++){
                Graphics2D d=(Graphics2D)pen.create();
                if(side%2==1){d.translate(w,0);d.scale(-1,1);}
                if(side>=2){d.translate(0,h);d.scale(1,-1);}
                d.scale(unit,unit);
                d.setStroke(new BasicStroke(0.46f));
                if(n==1){
                    d.setColor(new Color(0x153c30));
                    d.fillArc(-27,-27,54,54,270,90);
                    d.setColor(new Color(gold));
                    for(int i=0;i<3;i++)d.drawArc(-26-i*2,-26-i*2,52+i*4,52+i*4,270,90);
                    for(int j=0;j<8;j++){
                        Graphics2D leaf=(Graphics2D)d.create();
                        leaf.rotate(.09+j*.20);
                        leaf.translate(17,0);leaf.rotate(.72);
                        leaf.setColor(new Color(j%2==0?0xc27027:0x617442));
                        leaf.fillOval(-6,-2,13,4);
                        leaf.setColor(new Color(gold));leaf.drawOval(-6,-2,13,4);leaf.drawLine(-6,0,6,0);
                        leaf.dispose();
                    }
                    d.drawArc(3,3,10,10,0,305);d.drawArc(6,5,6,6,180,210);
                }else if(n==47){
                    for(int j=0;j<5;j++){
                        d.setColor(new Color(j%2==0?0xa8281b:0xffdd91));
                        d.fillPolygon(new int[]{0,6*j,6*j+6},new int[]{0,30-6*j,24-6*j},3);
                    }
                }else if(n==46){
                    for(int j=0;j<5;j++){int z=4+j*6;
                        d.drawLine(z-2,5,z+2,5);d.drawLine(z,2,z,8);
                        d.drawLine(z-1,4,z+1,6);d.drawLine(z+1,4,z-1,6);
                    }
                }else{
                    for(int j=1;j<=8;j++)d.drawLine(0,0,j*4,36-j*4);
                }
                d.dispose();
            }
        }
        if(n==5||n==17){
            pen.setColor(new Color(n==17?red:gold));
            for(int side=0;side<4;side++){
                Graphics2D d=(Graphics2D)pen.create();
                if(side%2==1){d.translate(w,0);d.scale(-1,1);}
                if(side>=2){d.translate(0,h);d.scale(1,-1);}
                if(n==48){
                    for(int z=1;z<=9;z++)d.drawLine(0,0,z*u*2,(10-z)*u*2);
                }else{
                    for(int j=0;j<8;j++){
                        d.translate(u*1.95,u*(j<3?.95:.32));d.rotate(-.10);
                        d.setColor(new Color(j%2==0?0x87572b:0x193e33));d.fillOval(-u,0,u*4,u*2);
                        d.setColor(new Color(n==17?red:gold));d.drawOval(-u,0,u*4,u*2);
                        d.drawLine(-u,u,u*3,u);
                    }
                }
                d.dispose();
            }
            pen.drawRect(k,k,w-2*k,h-2*k);
        }
        pen.dispose();return im.getRGB(0,0,w,h,out,0,w);
    }
    public static void main(String[] args)throws Exception{
        DataInputStream in=new DataInputStream(new BufferedInputStream(System.in));
        DataOutputStream out=new DataOutputStream(new BufferedOutputStream(System.out));
        Atlas a=null;
        while(true){
            int id=in.read();
            if(id<0)return;
            if(id==0){
                int w=in.readInt(),h=in.readInt();
                if(w<1||h<1||w*(long)h>6000000)throw new IOException("Unsupported resolution");
                byte[] rgb=new byte[3*w*h];in.readFully(rgb);a=new Atlas(w,h,rgb);continue;
            }
            int[] pixels=a.draw((byte)id);
            byte[] row=new byte[a.w*3];
            for(int i=0;i<pixels.length;){
                for(int x=0;x<row.length;){
                    int c=pixels[i++];row[x++]=(byte)(c>>16);row[x++]=(byte)(c>>8);row[x++]=(byte)c;
                }
                out.write(row);
            }
            out.flush();
        }
    }
}
