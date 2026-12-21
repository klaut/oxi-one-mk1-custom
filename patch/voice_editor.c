/* MkI held-step Voices page and note lifetime hooks. The storage layer owns
 * the rows. Editor state lives after the tag, never in a serialized record. */
typedef unsigned char u8;
typedef signed char i8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef struct {
    u8 page, step, gesture, selected;
    char label[4][6];
    u8 pitch[8], slot[8];
} Editor;
_Static_assert(1156 + sizeof(Editor) == 1200, "Editor exceeds auxiliary buffer");
enum { POLY=1, CHORD=2, DOMINO=6, NONE=255 };
#define BYTE(a) (*(volatile u8 *)(a))
#define BUTTONS ((u8 *)0x20006e1c)
#define CLICKS ((u8 **)0x20006e54)
#define DELTA ((i8 *)0x20006e64)
#define MENU ((u8 *)0x2000006c)
#define PAD_COUNT BYTE(0x100015cc)
#define SEQ (*(u8 **)0x2000a150)
#define SORT (BYTE(0x20000030)==3)
extern u32 va_get_row(u8 *, u32), va_set_row(u8 *,u32,u32,u32);
extern void va_reset(u8 *);
extern u8 *pad_at(u32);
extern void *copy_bytes(void *,const void *,u32);
extern u32 parent_activity(void), native_activity(void);
extern u32 parent_editor(u8 *,u32,u32,u8 *);
extern void parent_domino(u8 *,u32), parent_key(u8 *,u8 *,u32);
extern void snapshot(u8 *), prepare(void), commit(void);
extern int format(char *,u32,const char *,...);
extern const char *note_name(u32);
extern int poly_pitch(u8 *,int,int,int), domino_pitch(u8 *,int);
extern void generate(u8 *,u32), voice_chord(u8 *,u8 *,u32);
extern int poly_slot(u8 *,int,int);
extern u32 original_note(u8 *,u32,int,int,u32);
extern void original_copy(u8 *,int,int,u32,u32,u32);
extern u32 original_export(u8 *,u8 *,u32,u32);
extern void original_remove(u8 *,u32,u32,u32), original_erase(u8 *,u32,u32,u32);
extern void original_sequence(u8 *,u8 *);
extern void alert(const char *,u32,const char *,...);
extern void import_domino(u8 *,const u8 *,u32);

static u8 *extra(u8 *s) { return *(u8 **)(s+8); }
static u8 *data(u8 *s) { return *(u8 **)(s+4); }
static Editor *editor(u8 *s) { return (Editor *)(extra(s)+1156); }
static unsigned width(u8 *s) {
    return s[1]==POLY ? 7 : s[1]==CHORD ? 8 : s[1]==DOMINO ? 4 : 0;
}
static u32 get(u32 row, unsigned i) { return (row >> (4*i)) & 15; }
static u32 put(u32 row, unsigned i, unsigned v) {
    return (row & ~(15u << (4*i))) | (v << (4*i));
}
static int used(u32 row, unsigned v) {
    if (v) for (;row;row>>=4) if ((row & 15)==v) return 1;
    return 0;
}
static void set(u8 *s, unsigned n, u32 row) {
    if (!va_set_row(s,n,row,width(s))) va_set_row(s,n,0,0);
}
static void set_slot(u8 *s, unsigned n, unsigned i, unsigned v) {
    if (i>=width(s)) return;
    u32 other = put(va_get_row(s,n),i,0);
    set(s,n,put(other,i,used(other,v) ? 0 : v));
}
static u32 trim(u32 row, unsigned n) {
    return n>=8 ? row : row & ((1u << (4*n))-1);
}

/* Never infer chord members from the root. Copy the generated pitches and
 * restore the cache, recipe and generator scratch that playback shares. */
static unsigned pitches(u8 *s, unsigned n, Editor *e) {
    u8 *p=data(s), *x=extra(s);
    unsigned count=0;
    if (s[1]==CHORD) {
        p+=20*n;
        if (p[8]==NONE) return 0;
        u8 cache[8], type=x[n+1], inversion=x[n+129];
        u16 scratch=*(u16 *)0x20007058;
        copy_bytes(cache,p,8);
        generate(s,n);
        for (unsigned i=0;i<8;i++) if (p[i]<128) e->pitch[count++]=p[i];
        copy_bytes(p,cache,8);
        x[n+1]=type; x[n+129]=inversion;
        *(u16 *)0x20007058=scratch;
    } else if (s[1]==POLY) {
        for (unsigned i=0;i<7;i++) if (p[62*n+7+i]!=NONE) {
            e->slot[count]=i;
            e->pitch[count++]=poly_pitch(s,n,i,1);
        }
    } else {
        p+=17*n;
        if (!(p[0]&2) || p[5]>4) return 0;
        for (;count<p[5];count++) {
            e->slot[count]=count;
            e->pitch[count]=domino_pitch(s,(i8)p[count+1]);
        }
        return count; /* Domino keeps stored order. */
    }
    for (unsigned i=1;i<count;i++) {
        unsigned j=i, pitch=e->pitch[i], slot=s[1]==POLY ? e->slot[i] : 0;
        while (j && pitch<e->pitch[j-1]) {
            e->pitch[j]=e->pitch[j-1];
            if (s[1]==POLY) e->slot[j]=e->slot[j-1];
            --j;
        }
        e->pitch[j]=pitch;
        if (s[1]==POLY) e->slot[j]=slot;
    }
    if (s[1]==CHORD) for (unsigned i=0;i<count;i++) e->slot[i]=i;
    return count;
}


/* Match stored ties by note identity. A Poly chain can visit a different
 * physical slot on every step. Chord ties require the same recipe. */
static int adjacent(u8 *s,unsigned n,unsigned i,int dir) {
    unsigned next=n+dir;
    if (next>=128 || s[1]==DOMINO) return -1;
    unsigned left=dir<0 ? next : n;
    if (s[1]==CHORD) {
        u8 *p=data(s)+20*left, *x=extra(s)+left;
        if (p[11]<100 || p[8]==NONE || p[8]!=p[28] || p[10]!=p[30] ||
            x[1]!=x[2] || x[129]!=x[130] || x[257]!=x[258]) return -1;
        return i;
    }
    u8 *p=data(s)+62*n+i, *q=data(s)+62*next;
    if (p[7]==NONE || (dir>0 && p[28]<100)) return -1;
    for (unsigned j=0;j<7;j++)
        if (p[7]==q[j+7] && p[21]==q[j+21] && (dir>0 || q[j+28]>=100))
            return j;
    return -1;
}

/* Check the entire chain before reserving a voice. Use a separate pass
 * to commit only after taking the single gesture's undo snapshot. */
static u32 chain(u8 *s,unsigned n,unsigned i,int value) {
    u32 blocked=0;
    for (int dir=-1;dir<=1;dir+=2) {
        unsigned step=n, slot=i;
        int other;
        while ((other=adjacent(s,step,slot,dir))>=0) {
            step+=dir;
            slot=other;
            if (value>=0) set_slot(s,step,slot,value);
            else {
                u32 row=put(va_get_row(s,step),slot,0);
                for (;row;row>>=4) blocked|=1u<<(row&15);
            }
        }
    }
    return blocked & ~1u;
}

/* A turn advances through available choices, counting detents and stopping
 * at either end. Skip explicit reservations without touching their owners. */
static u32 turn(u32 row, unsigned slot, int delta, unsigned limit, u32 blocked) {
    int dir=delta<0 ? -1 : 1, v=get(row,slot);
    u32 rest=put(row,slot,0);
    while (delta) {
        int next=v;
        do {
            next+=dir;
            if ((unsigned)next>limit) return put(rest,slot,v);
        } while (used(rest,next) || (blocked & (1u<<next)));
        v=next;
        delta-=dir;
    }
    return put(rest,slot,v);
}

static void routes(char *p,u8 *s,unsigned v) {
    const u8 *map=*(const u8 **)0x20006c78;
    unsigned masks[2]={0,0};
    if (map) for (unsigned k=0;k<2;k++,map+=48)
        for (unsigned j=0;j<8;j++)
            if (map[j]==*s && (map[8+j]==0 || map[8+j]==2) && map[16+j]==v-1)
                masks[k]|=1u<<j;
    unsigned cv=masks[0], gate=masks[1];
    if (!cv || !gate) format(p,12,"%s",cv ? "No Gate" : gate ? "No CV" : "Unrouted");
    else {
        unsigned i=0;
        for (unsigned k=0;k<2;k++) {
            if (k) p[i++]=' ';
            p[i++]=k?'G':'C';
            if (!k) p[i++]='V';
            unsigned bits=masks[k];
            for (unsigned j=0;j<8;j++) if ((bits>>j)&1)
                p[i++]='1'+j;
        }
        p[i]=0;
    }
}

static void draw(u8 *s, unsigned n, Editor *e, unsigned count) {
    unsigned domino=s[1]==DOMINO, offset=!domino && e->page==2 ? 4 : 0;
    unsigned page=domino?6:e->page, pages=domino?6:1+(count>4);
    u32 before=va_get_row(s,n), row=before;
    if (domino) BYTE(0x20009340)=1;
    prepare();
    for (unsigned i=0;i<4;i++) {
        unsigned pos=offset+i;
        int delta=DELTA[i], reset=*CLICKS[i]==128;
        DELTA[i]=0;
        if (reset) *CLICKS[i]=0;
        char *name=e->label[i], *value=(char *)MENU+20+i*12;
        *(char **)(MENU+16+i*12)=name;
        *name=*value=0;
        if (pos>=count) continue;
        unsigned pitch=e->pitch[pos], slot=e->slot[pos];
        if (pitch<128) format(name,6,"%s%d",note_name(pitch),(int)(pitch/12)-2);
        else format(name,6,"#%u",pos+1);
        if (SORT && (delta || reset)) {
            row=reset ? put(row,slot,0) : turn(row,slot,delta,width(s),chain(s,n,slot,-1));
            e->selected=pos;
        }
        unsigned v=get(row,slot);
        if (v) format(value,7,"V%u",v);
        else format(value,7,"Auto");
    }
    if (row!=before) {
        if (!(e->gesture&1)) { snapshot(s); e->gesture|=1; }
        set(s,n,row);
        if (!domino) for (unsigned i=0;i<width(s);i++)
            if (get(before,i)!=get(row,i)) chain(s,n,i,get(row,i));
    }
    char *title=*(char **)MENU;
    if (!SORT) format(title,24,"Voices %u/%u Use SORT",page,pages);
    else if (e->selected>=count || e->selected<offset || e->selected>=offset+4)
        format(title,24,"Voices %u/%u Step %u",page,pages,n+1);
    else {
        char info[21];
        unsigned v=get(row,e->slot[e->selected]);
        if (v) routes(info,s,v); else format(info,20,"Auto");
        format(title,24,"Voices %u/%u %s %s",page,pages,e->label[e->selected-offset],info);
    }
    commit();
}

/* Page is volatile. Poly/Chord keep the sorted slot list for one hold.
 * Gesture holds a 0xc0 marker, the count in bits 1..4 and undo in bit 0. */
u32 ve_activity(void) {
    u8 *s=SEQ;
    if (!s || !width(s) || !extra(s)) return parent_activity();
    Editor *e=editor(s);
    u8 *p=PAD_COUNT==1 ? pad_at(0) : 0;
    if (!p || p[2] || *(u16 *)(p+4)<72 || BYTE(0x200000f8)!=6 ||
        BYTE(0x200092c4) || p[0]>=16 || p[1]>=8) {
        if ((e->gesture & 0xe0)==0xc0) {
            e->page=e->gesture=0;
            e->selected=NONE;
        }
        return parent_activity();
    }
    if (s[1]==DOMINO) {
        unsigned r=parent_activity();
        if (p[1]>=6 && extra(s)[0x20]==5) {
            p[13]=1;
            /* Copy on a held note pad first captures a normal complete
             * step. While Copy remains down, a knob click selects just
             * one note in that frozen record. No extra clipboard RAM. */
            const u8 *header=(const u8 *)0x10006e84;
            if (BUTTONS[19]==0 && BUTTONS[0x4c]==1 && BYTE(0x20006de2)==255 &&
                header[0]==s[0] && header[1]==6 && !header[6] && header[4]==255 &&
                header[5]==p[0]+16*(7-p[1]) && *(u32 *)0x20006dd0==1) {
                u8 *clip=*(u8 **)0x20006c90;
                if (clip && *(u8 **)0x20006c80==clip+35 && (clip[0]&2) &&
                    clip[5]<=4 && clip[34]<128) {
                    for (unsigned i=0;i<clip[5];i++) if (*CLICKS[i]==128) {
                        *CLICKS[i]=0; e->page=3;
                        clip[33]=get(clip[33]|(u32)clip[34]<<8,i);
                        clip[34]=128+i;
                        alert("Copy",4095,"Domino note %u",i+1);
                        break;
                    }
                }
            }
        }
        return r;
    }
    if ((e->gesture & 0xe0)!=0xc0) e->page=0;
    unsigned n=BYTE(0x20009345)*16+p[0];
    if (n>=128 || (s[1]==CHORD && BYTE(0x20009346)) || !BYTE(0x20009348) || *(u16 *)0x2000934c!=n ||
        *(u16 *)0x2000934e!=p[1] || BYTE(0x20006de2)!=255) {
        e->page=0;
        return native_activity();
    }
    if (BUTTONS[2]==128 && BUTTONS[0x4c]==1) {
        if (!e->page) {
            unsigned count=pitches(s,n,e);
            if (!count) return native_activity();
            e->gesture=0xc0|(count<<1)|((e->gesture & 0xe1)==0xc1);
            e->step=n;
        }
        e->selected=NONE;
        if (++e->page>1+(((e->gesture>>1)&15)>4)) e->page=0;
        /* Suppress the short-release tap even in the 72..142 overlap
         * with the held editor. Poly uses 0x81 for an octave reset request
         * on release. Never apply that sentinel to an assignment edit. */
        if (s[1]==POLY && BYTE(0x20009344)==0x81) BYTE(0x20009344)=0;
        p[13]=1;
        BUTTONS[2]=0;
        p[12]=0;
        return 1;
    }
    return native_activity();
}

u32 ve_editor(u8 *s,u32 a,u32 b,u8 *activity) {
    if ((s[1]==POLY || s[1]==CHORD) && extra(s)) {
        Editor *e=editor(s);
        if ((e->gesture & 0xe0)==0xc0 && e->page && e->page<=2 && e->step<128 && ((e->gesture>>1)&15)<=width(s) &&
            PAD_COUNT==1 && !pad_at(0)[2]) {
            u8 *pad=pad_at(0);
            if (pad[12]!=2 || *activity || *(u32 *)DELTA) {
                draw(s,e->step,e,(e->gesture>>1)&15);
                pad[12]=2;
            }
            return 1;
        }
    }
    u32 r=parent_editor(s,a,b,activity);
    /* A two-pad tie writes individual gates instead of using copy_step.
     * Mirror the originating slot when the second grid pad is released. */
    if (s[1]==POLY && PAD_COUNT==2) {
        u8 *first=pad_at(0), *last=pad_at(1);
        if ((first[2]==127 || last[2]==127) && first[1]==last[1]) {
            unsigned n=BYTE(0x20009345)*16+first[0];
            int i=n<128 ? poly_slot(s,n,first[1]) : -1;
            if ((unsigned)i<7) {
                int prior;
                while ((prior=adjacent(s,n,i,-1))>=0) { --n; i=prior; }
                if (adjacent(s,n,i,1)>=0) chain(s,n,i,get(va_get_row(s,n),i));
            }
        }
    }
    if (s[1]==CHORD && PAD_COUNT && PAD_COUNT<=15) {
        for (unsigned i=0;i<PAD_COUNT;i++) {
            u8 *p=pad_at(i);
            unsigned n=BYTE(0x20009345)*16+p[0];
            if (p[2]==127 && n<128 && data(s)[20*n+8]==NONE && va_get_row(s,n))
                set(s,n,0);
        }
    }
    return r;
}

void ve_domino(u8 *s,unsigned n) {
    unsigned page=extra(s)[0x20];
    if (page==5 && n<64) {
        Editor *e=editor(s);
        if (n!=e->step || (e->gesture & 0xe0)!=0xc0) { e->gesture=0xc0; e->selected=NONE; }
        e->step=n;
        draw(s,n,e,pitches(s,n,e));
        return;
    }
    int reset=!page && *CLICKS[1]==128;
    parent_domino(s,n);
    if (reset) set(s,n,0);
}

/* Editor-only generator call. A playback cache invalidation never edits
 * stored positions. Inversion keeps the low-to-high position mapping. */
void ve_chord(u8 *s,u8 *step,unsigned n) {
    voice_chord(s,step,n);
    unsigned count=0;
    for (unsigned i=0;i<8;i++) count+=step[i]<128;
    u32 row=va_get_row(s,n);
    if (row!=trim(row,count)) set(s,n,trim(row,count));
}

/* Stock Poly toggles existing notes and reuses the oldest slot on overflow.
 * Keep read-only lookups on their original fast path (see Thumb entry). */
u32 ve_note(u8 *s,u32 n,int pitch,int oct,u32 op) {
    u32 row=va_get_row(s,n);
    u8 before[7];
    if (row) copy_bytes(before,data(s)+62*n+7,7);
    u32 rc=original_note(s,n,pitch,oct,op);
    if (row) {
        u8 *p=data(s)+62*n+7;
        for (unsigned j=0;j<7;j++)
            if (p[j]!=before[j] || p[j]==NONE || (op==1 && rc==j))
                row=put(row,j,0);
        set(s,n,row);
    }
    return rc;
}

void ve_delete_slot(u8 *p,unsigned slot) {
    /* This native routine receives only a step pointer. Resolve the owner
     * through the firmware's own four sequencer pointers. */
    for (unsigned i=0;i<4;i++) {
        u8 *s=((u8 *const *)0x08067e38)[i];
        if (s[1]!=POLY || !data(s) || !extra(s)) continue;
        u32 offset=(u32)p-(u32)data(s);
        if (offset<128*62 && offset%62==0 && slot<7) {
            unsigned n=offset/62;
            if (va_get_row(s,n)) set_slot(s,n,slot,0);
            return;
        }
    }
}

void ve_clear(u8 *s,unsigned n) {
    if (s[1]==POLY && va_get_row(s,n)) set(s,n,0);
}

void ve_erase(u8 *s,u32 n,u32 lane,u32 keep) {
    original_erase(s,n,lane,keep);
    if (s[1]==CHORD && n<128 && data(s)[20*n+8]==NONE && va_get_row(s,n))
        set(s,n,0);
}

void ve_remove(u8 *s,u32 n,u32 lane,u32 span) {
    original_remove(s,n,lane,span);
    if (s[1]==CHORD) for (unsigned i=n;i<128 && i-n<=span;i++) set(s,i,0);
}

/* Match short Domino lists by signed stored degree. Deleting a middle
 * key compacts the pitch array. Never copy a choice to a replacement. */
static u32 match(u32 row,const u8 *p,const u8 *notes,unsigned count) {
    u32 result=0;
    if ((p[0]&2) && p[5]<=4 && count<=4) {
        for (unsigned i=0;i<count;i++) for (unsigned j=0;j<p[5];j++)
            if (p[j+1]==notes[i]) {
                result=put(result,i,get(row,j));
                row=put(row,j,0);
                break;
            }
    }
    return result;
}
void ve_key(u8 *s,u8 *pad,u32 n) {
    if (n>=64) return;
    u8 *p=data(s)+17*n, old[6];
    u32 row=va_get_row(s,n);
    copy_bytes(old,p,6);
    parent_key(s,pad,n);
    if (row) set(s,n,match(row,old,p+1,p[5]));
}
void ve_capture(u8 *s,u32 n,u8 *notes,u32 count) {
    if (n>=64) return;
    u32 row=va_get_row(s,n);
    if (row) {
        u8 *p=data(s)+17*n;
        u32 replacement=match(row,p,notes,count);
        /* Store the new count first so that va_set_row can validate it. */
        p[5]=count;
        set(s,n,replacement);
    }
}
void ve_toggle(u8 *s,u32 n) { if (va_get_row(s,n)) set(s,n,0); }

/* The last step in a rotation bypasses copy_step. Use the spare six bytes
 * after the longest native stack record in the shift routine for its row. */
void *ve_save_end(u8 *buf,u8 *p,u32 len,u8 *s) {
    if (s[1]==POLY || s[1]==CHORD) {
        u32 row=va_get_row(s,((u32)p-(u32)data(s))/len);
        copy_bytes(buf+len,&row,4);
    }
    return copy_bytes(buf,p,len);
}
void *ve_restore_end(u8 *p,u8 *buf,u32 len,u8 *s) {
    copy_bytes(p,buf,len);
    if (s[1]==POLY || s[1]==CHORD) {
        u32 row;
        copy_bytes(&row,buf+len,4);
        set(s,((u32)p-(u32)data(s))/len,row);
    }
    return p;
}

void ve_copy(u8 *s,int from,int to,u32 target,u32 slot,u32 mods) {
    slot&=255;
    unsigned w=width(s);
    if (w && ((unsigned)from>=(w==4?64u:128u) || (unsigned)to>=(w==4?64u:128u)
              || target>=8 || (w==7 && slot!=255 && slot>=7))) return;
    u32 row=w ? va_get_row(s,from) : 0;
    original_copy(s,from,to,target,slot,mods);
    if (!w) return;
    if (w==7 && slot!=255) {
        int dest=poly_slot(s,to,target);
        if ((unsigned)dest<7) set_slot(s,to,dest,get(row,slot));
    } else set(s,to,row);
}

/* Per-note Poly clipboard gets a voice byte. Pack whole Poly columns into
 * the unused high bits of the seven slot-order bytes, leaving the native
 * 59-byte maximum unchanged. The import hook strips them before return. */
u32 ve_export(u8 *s,u8 *out,u32 n,u32 slot) {
    if (n>=128 || (s[1]==POLY && slot!=~0u && slot>=7)) return 0;
    u32 len=original_export(s,out,n,slot);
    if (!len || !width(s)) return len;
    u32 row=va_get_row(s,n);
    if (s[1]==POLY) {
        if (slot!=~0u) out[len++]=get(row,slot);
        else for (unsigned i=0,j=1;i<7;i++) {
            out[j]=(out[j]&31)|(get(row,i)<<5);
            j+=out[j+1]==NONE?2:8;
        }
    } else {
        unsigned bytes=s[1]==CHORD ? 4 : 2;
        copy_bytes(out+len,&row,bytes);
        len+=bytes;
    }
    return len;
}
void ve_column(u8 *s,u8 *p) {
    u32 row=0;
    for (unsigned i=0;i<7;i++) {
        row=put(row,i,p[i]>>5);
        p[i]&=31;
        if (p[i]==31) p[i]=NONE; /* reduced capacity sentinel */
    }
    set(s,((u32)p-(u32)data(s))/62,row);
}
void ve_single(u8 *s,u32 n,u32 slot,unsigned index) {
    if (n<128 && slot<7 && index<64) {
        const u8 *clip=((u8 *const *)0x20006c90)[index];
        if (clip) set_slot(s,n,slot,clip[8]);
    }
}
void ve_paste_chord(u8 *s,const u8 *clip,u8 *p) {
    unsigned n=(u32)p-(u32)extra(s);
    u32 row;
    copy_bytes(&row,clip+11,4);
    if (n<128) set(s,n,row);
}
void ve_paste_domino(u8 *s,const u8 *clip,u32 n) {
    if (n>=64) return;
    if (clip[34]>=128) {
        unsigned j=clip[34]-128;
        u8 *p=data(s)+17*n;
        unsigned count=(p[0]&2)?p[5]:0;
        if (j>=4 || j>=clip[5] || count>=4) return;
        for (unsigned i=0;i<count;i++) if (p[1+i]==clip[1+j]) return;
        if (!count) {
            p[0]|=2;
            p[6]=clip[6]; p[7]=clip[7];
            p[2]=p[3]=p[4]=255;
            set(s,n,0);
        }
        p[1+count]=clip[1+j];
        p[5]=count+1;
        set_slot(s,n,count,clip[33]);
        if (s[0xf6]<n) s[0xf6]=n;
        return;
    }
    import_domino(s,clip,n);
    set(s,n,clip[33]|(u32)clip[34]<<8);
}

void ve_sequence(u8 *dst,u8 *src) {
    if (dst==src) return;
    unsigned from=src[1], to=dst[1];
    original_sequence(dst,src);
    if (from==DOMINO && dst[1]==DOMINO) {
        /* The native common-settings copy omits Domino's step records. */
        copy_bytes(data(dst),data(src),0x840);
        for (unsigned i=0;i<64;i++) {
            u8 *x=data(dst)+0x440+16*i;
            x[13]=128; x[14]=0;
        }
        extra(dst)[0]=extra(src)[0];
        extra(dst)[1]=extra(src)[1];
        copy_bytes(extra(dst)+16,extra(src)+16,3);
    }
    if (width(dst)) {
        va_reset(dst);
        if (from==to && dst[1]==from)
            copy_bytes(extra(dst)+640,extra(src)+640,516);
    }
}

/* The parent has no horizontal Domino note rotation. Enter only from
 * its non-MOD Shift+arrow path, after the stock undo snapshot. Keep the
 * independent trigger, tie, probability, offset, and MOD lanes in place. */
static void move_domino(u8 *s,unsigned to,const u8 *p,const u8 *x,u32 row) {
    u8 *d=data(s)+17*to, *a=data(s)+0x440+16*to;
    d[0]=(d[0]&~2u)|(p[0]&2);
    copy_bytes(d+1,p+1,7);
    d[9]=p[9]; d[12]=p[12];
    a[0]=x[0]; a[2]=x[2]; a[4]=x[4];
    copy_bytes(a+6,x+6,7);
    a[13]=128; a[14]=0; a[15]=x[15];
    set(s,to,row);
}
void ve_rotate(u8 *s,u32 dir) {
    unsigned lo=s[0xee], hi=s[0xf6];
    if (PAD_COUNT) {
        if (PAD_COUNT!=2) return;
        u8 *a=pad_at(0), *b=pad_at(1);
        if (a[1]<6 || a[1]>7 || b[1]<6 || b[1]>7 || a[0]>15 || b[0]>15) return;
        lo=a[0]+16*(7-a[1]);
        hi=b[0]+16*(7-b[1]);
        if (hi<lo) { unsigned t=hi; hi=lo; lo=t; }
    }
    if (hi>=64 || lo>=hi) return;
    unsigned i=dir?hi:lo, last=dir?lo:hi;
    u8 p[17],x[16],*base=data(s);
    u32 row=va_get_row(s,i);
    copy_bytes(p,base+17*i,17);
    copy_bytes(x,base+0x440+16*i,16);
    while (i!=last) {
        unsigned j=dir ? i-1 : i+1;
        move_domino(s,i,base+17*j,base+0x440+16*j,va_get_row(s,j));
        i=j;
    }
    move_domino(s,last,p,x,row);
}

/* Use the original toast slot before the conversion starts. */
void ve_message(u8 *dst,u8 *src,const char *heading,const char *message) {
    if (src[1]!=dst[1] && width(src)) {
        for (unsigned i=0;i<128;i++) if (va_get_row(src,i)) {
            alert("Voices",4095,"Cross-mode Auto");
            return;
        }
    }
    alert(heading,4095,message,src[0]+1);
}

/* Domino has two independent lengths. Duplicate only its note run,
 * including repeat/accumulator settings, without extending the rhythm. */
extern void set_end(u8 *,unsigned,unsigned);
void ve_duplicate(u8 *s) {
    unsigned lo=s[0xee], hi=s[0xf6], end=hi;
    if (hi>=63 || lo>hi) return;
    for (unsigned j=lo;j<=hi && end<63;j++)
        move_domino(s,++end,data(s)+17*j,data(s)+0x440+16*j,va_get_row(s,j));
    set_end(s,1,end);
}

/* A click while Copy is held normally copies Scale/Root on knobs 3/4.
 * Suppress only the held phase of this consumed Domino gesture. */
extern u32 parent_copy_button(u8 *,u8 *,u32,u8 *,u8 **);
u32 ve_copy_button(u8 *enc,u8 *key,u32 shift,u8 *buttons,u8 **owner) {
    u8 *s=SEQ;
    if (s && s[1]==DOMINO && extra(s) && editor(s)->page==3 &&
        (editor(s)->gesture&0xe0)==0xc0) {
        if (!*key) return 1;
        editor(s)->page=0;
    }
    return parent_copy_button(enc,key,shift,buttons,owner);
}
