fn main(){
 let v:Vec<u64>=std::env::args().skip(1).map(|x|x.parse().unwrap()).collect();
 println!("{}",80*v[0]/v[1]+20*v[2]/v[3]);
}
