resource "aws_db_instance" "orders_db" {
  identifier            = "orders-db"
  engine                = "postgres"
  engine_version        = "13.4"
  instance_class        = "db.t3.micro"
  allocated_storage     = 20
  username              = "admin"
  password              = "securepassword123"
  vpc_security_group_ids = [aws_security_group.orders_sg.id]
  subnet_group_name     = aws_db_subnet_group.orders_subnet_group.name
  multi_az              = false
  publicly_accessible   = false
}

resource "aws_security_group" "orders_sg" {
  name        = "orders-sg"
  description = "Security group for orders database"

  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/16"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_db_subnet_group" "orders_subnet_group" {
  name       = "orders-subnet-group"
  subnet_ids = [aws_subnet.orders_subnet.id]
}

resource "aws_subnet" "orders_subnet" {
  vpc_id            = aws_vpc.orders_vpc.id
  cidr_block        = "10.0.1.0/24"
  availability_zone = "us-west-2a"
}

resource "aws_vpc" "orders_vpc" {
  cidr_block = "10.0.0.0/16"
}
