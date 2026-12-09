"""Find an orthogonal route between documented ports without changing topology."""
from heapq import heappop, heappush
from itertools import pairwise


def between(start,end,side_a,side_b,boxes,canvas):
    delta={'left':(-1,0),'right':(1,0),'top':(0,-1),'bottom':(0,1)}
    def outside(pt,side):
        dx,dy=delta[side]
        return (pt[0]+12*dx,pt[1]+12*dy)
    first,last=outside(start,side_a),outside(end,side_b)
    width,height=canvas
    def inside(p):
        return 15<=p[0]<=width-15 and 54<=p[1]<=height-59
    def clear(p,q):
        for x,y,w,h in boxes:
            if p[0]==q[0] and x<p[0]<x+w and max(p[1],q[1])>y and min(p[1],q[1])<y+h:
                return False
            if p[1]==q[1] and y<p[1]<y+h and max(p[0],q[0])>x and min(p[0],q[0])<x+w:
                return False
        return True
    if not all(map(inside,[first,last])) or not clear(start,first) or not clear(last,end):
        raise ValueError('Port exit lacks clearance; adjust component layout')
    xs=sorted({first[0],last[0],*(v for x,y,w,h in boxes for v in [x-12,x+w+12] if 15<=v<=width-15)})
    ys=sorted({first[1],last[1],*(v for x,y,w,h in boxes for v in [y-12,y+h+12] if 54<=v<=height-59)})
    if len(xs)*len(ys)>20000:
        raise ValueError('Large routing grid; supply waypoints')
    origin=(xs.index(first[0]),ys.index(first[1]),0)
    queue=[(0,origin)]
    costs={origin:0}
    prev={}
    while queue:
        cost,state=heappop(queue)
        if cost!=costs[state]:
            continue
        i,j,axis=state
        pt=(xs[i],ys[j])
        if pt==last:
            path=[end,pt]
            while state in prev:
                state=prev[state]
                path.append((xs[state[0]],ys[state[1]]))
            path.append(start)
            simple=[]
            for p in reversed(path):
                if simple and simple[-1]==p:
                    continue
                if len(simple)>1:
                    a,b=simple[-2:]
                    if (a[0]==b[0]==p[0] and (b[1]-a[1])*(p[1]-b[1])>0) or (a[1]==b[1]==p[1] and (b[0]-a[0])*(p[0]-b[0])>0):
                        simple.pop()
                simple.append(p)
            return simple[1:-1]
        for u,v,d in [(i-1,j,1),(i+1,j,1),(i,j-1,2),(i,j+1,2)]:
            if not 0<=u<len(xs) or not 0<=v<len(ys):
                continue
            q=(xs[u],ys[v])
            new=(u,v,d)
            val=cost+abs(pt[0]-q[0])+abs(pt[1]-q[1])+(16 if axis and axis!=d else 0)
            if val<costs.get(new,float('inf')) and clear(pt,q):
                costs[new]=val
                prev[new]=state
                heappush(queue,(val,new))
    raise ValueError('No clear route; adjust layout or supply explicit verified waypoints')
