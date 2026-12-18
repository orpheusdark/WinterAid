export const screenLabels:Record<string,string>={Overview:'Home',Inventory:'Intake',Deliveries:'Deliveries',Messages:'Chats',Profile:'Profile',Leaderboard:'Leaderboard','My donations':'Donations',Post:'Donate',Discover:'Explore',Allocation:'Plan deliveries',Setup:'Campaign setup',Members:'Member approvals',Requests:'Requests',Locations:'Shelter location',Activity:'Activity',Campaigns:'Campaigns',Support:'Support'};

const navigation:Record<string,{tabs:string[];tools:string[]}>= {
  COORDINATOR:{tabs:['Overview','Inventory','Deliveries','Messages','Leaderboard'],tools:['Allocation','Members','Setup','Activity']},
  DONOR:{tabs:['Overview','My donations','Post','Messages','Leaderboard'],tools:['Discover']},
  SHELTER:{tabs:['Overview','Requests','Deliveries','Messages'],tools:['Locations']},
  VOLUNTEER:{tabs:['Overview','Deliveries','Messages','Leaderboard'],tools:['Discover']},
};

export function campaignNavigation(role?:string){return role&&navigation[role]?navigation[role]:{tabs:['Overview'],tools:[]}}
