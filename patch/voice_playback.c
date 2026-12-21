/* Per-step CV destinations for the MkI. Only actual attacks enter this
 * ledger. The scheduler still owns probability, MIDI and gate deadlines.
 * The two original allocator records remain in use on all-Auto playback. */
typedef unsigned char u8;
typedef unsigned u32;
typedef signed char i8;
enum { POLY=1, CHORD=2, DOMINO=6, WAIT=8, LIVE=254, NONE=255 };
#define TAG 0x56504c00u
#define SORT (*(volatile u8 *)0x20000030 == 3)
#define MAP (*(u8 **)0x20006c78)
#define SEQS ((u8 *const *)0x08067e38)
typedef struct { u8 pitch, velocity, length, glide; } Attack;
typedef struct {
    Attack a;
    u8 request, slot, live, lane;
} Key;
typedef struct {
    u32 tag;
    u8 count, fixed, batch, mask;
    Key key[8];
    Attack chord[4];
    u8 source[4], step, valid;
} Work;
_Static_assert(528+sizeof(Work)<=624,"Playback state overlaps pattern guard");
extern unsigned va_get_row(u8 *,unsigned);
extern void original_on(u8 *,int,unsigned,unsigned,unsigned,unsigned);
extern void original_off(u8 *,int,unsigned,unsigned);
extern void native_gate(unsigned,unsigned,unsigned);
extern void native_release(u8 *,unsigned);
extern void parent_articulate(u8 *,const u8 *,unsigned,unsigned);
extern void parent_repeat(u8 *,u8 *);
extern void parent_clock(u32,u8 *);
extern void parent_stop(u8 *), sorted_stop(u8 *), parent_mute(u8 *,unsigned);
extern void va_reset(u8 *);
extern u32 legacy_load(u8 *,const u8 *,u8 *,u32);
extern u32 extended_load(u8 *,const u8 *,u8 *,u32);
extern u32 parent_assignment(void);
extern void commit(void);
extern int format(char *,u32,const char *,...);

static u8 *extra(u8 *s) { return *(u8 **)(s+8); }
static Work *work(u8 *s) { return (Work *)(extra(s)+528); }
static Work *active(u8 *s) {
    if (!s || s[0]>=4 || (s[1]!=POLY && s[1]!=CHORD && s[1]!=DOMINO) || !extra(s)) return 0;
    Work *w=work(s);
    return w->tag==(TAG|s[1]) && w->count<=8 ? w : 0;
}
static u8 *record(u8 *s) { return (u8 *)0x2000983c+18*s[0]; }
static unsigned limit(u8 *s) {
    u8 *r=record(s);
    unsigned n=r[16]>r[88]?r[16]:r[88];
    /* ALL is deliberately absent from the numeric capacity count. An
     * ALL-only patch still tracks the lowest pitch including Auto notes. */
    if (!n) for (unsigned j=0;j<8;j++)
        if (MAP[48+j]==*s && MAP[64+j]==85 && (MAP[56+j]==0 || MAP[56+j]==2))
            return s[1]==DOMINO?4:8;
    if (s[1]==DOMINO && n>4) n=4;
    return n>8 ? 8 : n;
}
static unsigned choice(u32 row,unsigned i) {
    return i<8 ? (row>>(4*i))&15 : 0;
}
static Key *find(Work *w,unsigned note) {
    for (unsigned i=0;i<w->count;i++) if (w->key[i].a.pitch==note) return w->key+i;
    return 0;
}
static void remove_key(Work *w,unsigned i) {
    if (i<w->fixed) --w->fixed;
    --w->count;
    while (i<w->count) { w->key[i]=w->key[i+1]; ++i; }
}
static Key *append(Work *w,Attack a,unsigned request,unsigned live) {
    if (a.pitch>127 || w->count==8) return 0;
    Key *k=w->key+w->count++;
    k->a=a; k->slot=WAIT; k->request=request; k->live=live; k->lane=NONE;
    return k;
}

/* Adopt the notes already sounding when a mixed step begins. Do not sort
 * a live note into a different socket, even within the same output scan. */
static Work *begin(u8 *s) {
    Work *w=work(s);
    u8 *r=record(s);
    w->count=w->fixed=w->batch=w->mask=0;
    unsigned n=limit(s);
    for (unsigned i=0;i<8;i++) {
        if (s[1]!=DOMINO) {
            if (!(r[i]&128)) continue;
            Key *k=append(w,(Attack){r[i]&127,r[8+i],r[72+i],r[80+i]},0,1);
            if (k && i<n) k->slot=i;
        } else {
            /* Live Domino uses LRU. Step notes use indexed CV, including
             * an older all-Auto chord carried through a LEG transition. */
            unsigned v=(r[i]&128)?r[i]:r[72+i];
            if (v&128) {
                Key *k=append(w,(Attack){v&127,100,50,0},0,1);
                if (k) k->slot=i;
            }
        }
    }
    if (s[1]==DOMINO) {
        u8 *x=extra(s);
        for (unsigned i=0;i<4;i++) {
            unsigned p=(x[0x2f]&(1u<<i)) ? x[0x30+i] : s[12+i];
            if (p>127 || find(w,p)) continue;
            unsigned j=0;
            while (j<w->count && w->key[j].slot!=i) ++j;
            if (j<w->count) continue;
            Key *k=append(w,(Attack){p,100,50,0},0,0);
            if (k) k->slot=i;
        }
    }
    w->fixed=w->count;
    w->tag=TAG|s[1];
    return w;
}

/* Clear only our own two records. Capacity and other sequencers survive. */
static void clear_records(u8 *s) {
    u8 *r=record(s);
    for (unsigned i=0;i<8;i++) {
        r[i]=r[72+i]=0;
        r[8+i]=r[80+i]=7-i;
    }
    r[17]=r[89]=0;
}

/* A worker pass closes the pending group by clearing the existing high
 * count bit, just as on Custom22. Later attacks never displace its notes. */
static void before(u8 *s,Work *w,u8 old[8]) {
    if (s[1]==DOMINO || !(record(s)[89]&128)) w->fixed=w->count;
    for (unsigned i=0;i<8;i++) old[i]=NONE;
    for (unsigned i=0;i<w->count;i++) {
        Key *k=w->key+i;
        if (k->slot<8) old[k->slot]=k->a.pitch;
    }
}

/* Earliest waiting explicit request wins. Simultaneous requests are
 * resolved by pitch. Keep earlier groups ordered when compacting releases. */
static void allocate(u8 *s,Work *w) {
    unsigned used=0,n=limit(s);
    for (unsigned i=0;i<w->count;i++) {
        Key *k=w->key+i;
        if (i>=w->fixed) k->slot=WAIT;
        if (k->slot<8) used|=1u<<k->slot;
    }
    /* Sort the open Poly/Chord group, preserving arrival order of older
     * requests. Domino's automatic notes stay in stored entry order. */
    if (s[1]!=DOMINO) for (unsigned i=w->fixed+1;i<w->count;i++) {
        Key temp=w->key[i];
        unsigned j=i;
        while (j>w->fixed && w->key[j-1].a.pitch>temp.a.pitch) {
            w->key[j]=w->key[j-1]; --j;
        }
        w->key[j]=temp;
    }
    for (unsigned i=0;i<w->count;i++) {
        Key *k=w->key+i;
        unsigned v=k->request-1u;
        if (k->slot==WAIT && v<8 && !(used&(1u<<v))) {
            k->slot=v; used|=1u<<v;
        }
    }
    for (unsigned v=0;v<n;v++) {
        if (used&(1u<<v)) continue;
        Key *best=0;
        for (unsigned i=0;i<w->count;i++) {
            Key *k=w->key+i;
            if (k->slot!=WAIT || k->request) continue;
            if (!best || (s[1]!=DOMINO && k->a.pitch<best->a.pitch)) best=k;
        }
        if (!best) break;
        best->slot=v;
    }
}

static void gates(u8 *s,Key **at,unsigned changes) {
    const u8 *map=MAP;
    for (unsigned j=0;j<8;j++) {
        unsigned type=map[56+j], v=map[64+j];
        if (map[48+j]!=*s || (type!=0 && type!=2)) continue;
        Key *k=0;
        if (v==85) {
            for (unsigned i=0;i<8;i++)
                if (at[i] && (!k || at[i]->a.pitch<k->a.pitch)) k=at[i];
        } else {
            if (v>=8 || !(changes&(1u<<v))) continue;
            k=at[v];
        }
        u8 *g=(u8 *)0x10000360+4*j;
        *g=k!=0;
        *(short *)(g+2)=k?k->a.pitch:-1;
        unsigned value=k && (!type || k->a.velocity>=(i8)map[72+j]);
        native_gate(value,j,type?0:map[72+j]);
    }
}

static void render(u8 *s,Work *w,const u8 old[8],unsigned release,unsigned retrigger) {
    Key *at[8];
    for (unsigned i=0;i<8;i++) at[i]=0;
    unsigned dom=s[1]==DOMINO, changes=0, initial=1;
    u8 *r=record(s);
    for (unsigned i=0;i<w->count;i++) {
        Key *k=w->key+i;
        if (k->slot<8) at[k->slot]=k;
    }
    for (unsigned i=0;i<8;i++) {
        Key *k=at[i];
        unsigned p=k?k->a.pitch:NONE;
        if (old[i]!=NONE) initial=0;
        if (p==old[i] && !(retrigger&(1u<<i))) continue;
        changes|=1u<<i;
        if (i>=r[16]) continue;
        unsigned tag=dom?i:128+i;
        if (k) original_on(s,p,k->a.velocity,k->a.length,k->a.glide,tag);
        else original_off(s,old[i],tag,release);
    }
    if (changes) gates(s,at,initial?255:changes);
    if (!w->count && !w->batch) {
        clear_records(s);
        w->tag=0;
    } else if (!dom) {
        r[17]=w->count;
        r[89]=w->count | (w->fixed<w->count?128:0);
    }
}

static void attack(u8 *s,Work *w,Attack a,unsigned request,unsigned lane) {
    u8 old[8];
    before(s,w,old);
    Key *k=find(w,a.pitch);
    unsigned retrigger=0,live=lane==LIVE;
    if (k) {
        if (request && k->slot!=request-1) return;
        k->a=a;
        retrigger=1u<<k->slot;
    } else {
        k=append(w,a,request,live);
        if (!k) return;
        k->lane=lane;
        /* A free explicit destination does not disturb the current Auto
         * order. Avoid sorting the same growing chord for every lane. */
        if (request && request<=8 && old[request-1]==NONE) {
            k->slot=request-1;
            render(s,w,old,1,0);
            return;
        }
    }
    allocate(s,w);
    if (live) w->fixed=w->count;
    render(s,w,old,1,retrigger);
}

/* The ordinary and arpeggiated attacks both supply a source lane. Chord
 * ranks the actual generated cache, never the attack order or MIDI root. */
void vp_sequence(u8 *s,int pitch,unsigned velocity,unsigned gate,unsigned glide,unsigned lane) {
    unsigned step=s[lane>=8?0xe5:0x106], slot=lane&7;
    u32 row=SORT?va_get_row(s,step):0;
    Work *w=SORT?active(s):0;
    if (!row && !w) {
        original_on(s,pitch,velocity,gate,glide,255);
        return;
    }
    if ((unsigned)pitch>127) return;
    if (row && s[1]==CHORD) {
        u8 *p=*(u8 **)(s+4)+20*step;
        unsigned rank=0;
        for (unsigned j=0;j<8;j++)
            if (p[j]<p[slot] || (j<slot && p[j]==p[slot])) ++rank;
        slot=rank;
    }
    if (!w) w=begin(s);
    attack(s,w,(Attack){pitch,velocity,gate,glide},choice(row,slot),lane>=8?1:lane);
}

void vp_on(u8 *s,int p,unsigned vel,unsigned len,unsigned glide,unsigned tag) {
    Work *w=SORT?active(s):0;
    if (!w || (tag>=128 && tag<136)) {
        original_on(s,p,vel,len,glide,tag);
        return;
    }
    if ((unsigned)p>127) return;
    Attack a={p,vel,len,glide};
    if (w->batch && s[1]==DOMINO && tag!=LIVE) {
        unsigned i=tag==255?0:tag;
        if (i<4) { w->chord[i]=a; w->mask|=1u<<i; }
    } else attack(s,w,a,0,LIVE);
}

/* The native clock retires simultaneous deadlines one lane at a time.
 * Don't briefly promote a waiting key whose own deadline has passed
 * while its note-off is still later in the very same clock scan. */
static void expire(u8 *s,Work *w) {
    u32 now=*(volatile u32 *)0x200092c8;
    for (unsigned i=w->count;i;) {
        Key *k=w->key+--i;
        if (k->slot!=WAIT || k->live) continue;
        unsigned lane=k->lane;
        u32 end;
        if (lane>=8) {
            if (s[1]!=DOMINO || lane>=12) continue;
            u8 *x=extra(s);
            unsigned event=x[0x41];
            if (event>=14 || event>=x[0x40] || x[0x30+lane-8]!=k->a.pitch) continue;
            end=*(u32 *)(x+0x54+12*event);
        } else {
            if (s[12+lane]!=k->a.pitch) continue;
            end=*(u32 *)(s+0x94+4*(s[1]==DOMINO?0:lane));
        }
        if (end!=~0u && end<=now) remove_key(w,i);
    }
}

void vp_off(u8 *s,int p,unsigned tag,unsigned len) {
    Work *w=SORT?active(s):0;
    if (!w || (tag>=128 && tag<136)) {
        original_off(s,p,tag,len);
        return;
    }
    if (w->batch==2 || w->batch==4) return;
    Key *k=find(w,p);
    if (!k) return;
    u8 old[8];
    before(s,w,old);
    w->fixed=w->count;
    remove_key(w,k-w->key);
    expire(s,w);
    if (!s[0x2d6]) allocate(s,w);
    render(s,w,old,len,0);
}

/* The native Domino engine still performs quantization, MIDI, matching
 * LEG occurrences, probability, repeat scheduling and release bookkeeping.
 * Capture just the CV attacks during one call, then resolve them together. */
static void finish(u8 *s,Work *w,u32 row) {
    u8 old[8];
    before(s,w,old);
    unsigned repeat=w->batch==3, retrigger=0;
    if (w->batch==2) {
        for (unsigned i=w->count;i;) {
            Key *k=w->key+--i;
            if (k->live) continue;
            unsigned j=0;
            while (j<4 && (!(w->mask&(1u<<j)) || w->chord[j].pitch!=k->a.pitch)) ++j;
            if (j==4) remove_key(w,i);
        }
    }
    for (unsigned j=0;j<4;j++) {
        if (!(w->mask&(1u<<j))) continue;
        Attack a=w->chord[j];
        Key *k=find(w,a.pitch);
        unsigned slot=w->source[j]-1u;
        if (!k) {
            k=append(w,a,choice(row,slot<4?slot:j),0);
            if (k) k->lane=repeat?8+j:j;
        }
        else if (repeat && !k->live) {
            k->a=a;
            retrigger|=1u<<k->slot;
        } else if (!k->live) k->lane=j;
    }
    w->batch=0;
    allocate(s,w);
    w->fixed=w->count;
    render(s,w,old,0,retrigger);
}

void vp_articulate(u8 *s,const u8 *p,unsigned velocity,unsigned leg) {
    unsigned step=s[0x107];
    u32 row=SORT?va_get_row(s,step):0;
    Work *w=SORT?active(s):0;
    if (!row && !w) { parent_articulate(s,p,velocity,leg); return; }
    if (!w) w=begin(s);
    for (unsigned i=0;i<4;i++) w->source[i]=i<p[5]?p[13+i]:0;
    w->step=step;
    w->valid=0xa7;
    w->batch=leg?2:1;
    w->mask=0;
    parent_articulate(s,p,velocity,leg);
    finish(s,w,row);
}

void vp_repeat(u8 *s,u8 *event) {
    unsigned step=extra(s)[0x42]; /* Latched note lane, not current trigger. */
    u32 row=SORT?va_get_row(s,step):0;
    Work *w=SORT?active(s):0;
    if (!row && !w) { parent_repeat(s,event); return; }
    if (!w) w=begin(s);
    if (w->valid!=0xa7 || w->step!=step)
        for (unsigned i=0;i<4;i++) w->source[i]=i+1;
    w->batch=3;
    w->mask=0;
    parent_repeat(s,event);
    finish(s,w,row);
}

/* Stop/mute must not promote a waiting pitch during a sequence of offs. */
static void drain(u8 *s,Work *w) {
    u8 old[8];
    before(s,w,old);
    w->count=w->fixed=0;
    w->batch=4;
    render(s,w,old,1,0);
    clear_records(s);
}
void vp_clock(u32 now,u8 *s) {
    if (s[0x2d6]) {
        Work *w=active(s);
        if (w) { drain(s,w); w->tag=0; }
    }
    parent_clock(now,s);
}
void vp_stop(u8 *s) {
    Work *w=active(s);
    if (w) drain(s,w);
    parent_stop(s);
    if (w) w->tag=0;
}
void vp_mute(u8 *s,unsigned all) {
    Work *w=active(s);
    if (w) drain(s,w);
    parent_mute(s,all);
    if (w) w->tag=0;
}
void vp_reset(u8 *s) {
    if (active(s)) sorted_stop(s);
    /* Some mode initializers change the mode byte before the reset.
     * Never pass the previous ledger to the new mode's note handlers. */
    else if (extra(s)) {
        Work *w=work(s);
        if (w->tag==(TAG|POLY) || w->tag==(TAG|CHORD) || w->tag==(TAG|DOMINO)) {
            for (unsigned j=0;j<8;j++) {
                if (MAP[j]==*s && MAP[8+j]<=2) {
                    u8 *cv=(u8 *)0x10000000+108*j;
                    native_release(cv,cv[48]);
                }
                if (MAP[48+j]==*s && (MAP[56+j]==0 || MAP[56+j]==2)) {
                    u8 *g=(u8 *)0x10000360+4*j;
                    *g=0; *(short *)(g+2)=-1;
                    native_gate(0,j,MAP[56+j]?0:MAP[72+j]);
                }
            }
            clear_records(s);
            w->tag=0;
        }
    }
    va_reset(s);
}
u32 vp_extended(u8 *s,const u8 *p,u8 *out,u32 op) {
    if (active(s)) sorted_stop(s);
    return extended_load(s,p,out,op);
}
u32 vp_legacy(u8 *s,const u8 *p,u8 *out,u32 op) {
    if (active(s)) sorted_stop(s);
    return legacy_load(s,p,out,op);
}

/* Custom21 already closes ports when owners change. Handle in-place voice
 * changes too, and invalidate only waits affected by a changed route. */
unsigned vp_assignment(void) {
    u8 prior[80],*map=MAP;
    for (unsigned i=0;i<80;i++) prior[i]=map[i];
    unsigned result=parent_assignment();
    if (!SORT) return result;
    for (unsigned seq=0;seq<4;seq++) {
        u8 *s=SEQS[seq];
        Work *w=active(s);
        if (!w) continue;
        unsigned changed=0;
        for (unsigned side=0;side<=48;side+=48) for (unsigned j=0;j<8;j++) {
            unsigned i=side+j;
            if (prior[i]!=seq && map[i]!=seq) continue;
            if (prior[i]==map[i] && prior[i+8]==map[i+8] &&
                prior[i+16]==map[i+16] && prior[i+24]==map[i+24]) continue;
            if (prior[i]==seq && prior[i+16]<8) changed|=1u<<prior[i+16];
            if (map[i]==seq && map[i+16]<8) changed|=1u<<map[i+16];
            if (prior[i]!=map[i]) continue;
            if (side) {
                u8 *g=(u8 *)0x10000360+4*j;
                *g=0; *(short *)(g+2)=-1;
                native_gate(0,j,prior[i+8]==0?prior[i+24]:0);
            } else {
                u8 *cv=(u8 *)0x10000000+108*j;
                native_release(cv,cv[48]);
            }
        }
        if (!changed) continue;
        for (unsigned i=w->count;i;) {
            Key *k=w->key+--i;
            if (k->slot==WAIT && (!k->request || (changed&(1u<<(k->request-1)))))
                remove_key(w,i);
        }
        w->fixed=w->count;
        if (!w->count) { clear_records(s); w->tag=0; }
    }
    return result;
}

/* Do all formatting on the existing editor redraw, never in the clock. */
void vp_title(void) {
    u8 *s=*(u8 **)0x2000a150;
    Work *w=active(s);
    if (w && SORT) for (unsigned i=0;i<w->count;i++) {
        Key *k=w->key+i;
        if (k->slot==WAIT && k->request) {
            format(*(char **)0x2000006c,24,"Voices  V%u busy",k->request);
            break;
        }
    }
    commit();
}
