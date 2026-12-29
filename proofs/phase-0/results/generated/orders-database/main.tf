resource "aws_db_instance" "orders_db" {
  identifier            = "orders-db"
  engine                = "postgres"
  engine_version        = "13.4"
  instance_class        = "db.t3.medium"
  allocated_storage     = 20
  username              = "admin"
  password              = "securepassword123"
  db_subnet_group_name  = aws_db_subnet_group.orders_subnet_group.name
  vpc_security_group_ids = [aws_security_group.orders_sg.id]
  multi_az              = true
  publicly_accessible   = false
}

resource "aws_db_subnet_group" "orders_subnet_group" {
  name       = "orders-subnet-group"
  subnet_ids = [aws_subnet.orders_subnet1.id, aws_subnet.orders_subnet2.id]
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

resource "aws_subnet" "orders_subnet1" {
  vpc_id            = aws_vpc.orders_vpc.id
  cidr_block        = "10.0.1.0/24"
  availability_zone = "us-west-2a"
}

resource "aws_subnet" "orders_subnet2" {
  vpc_id            = aws_vpc.orders_vpc.id
  cidr_block        = "10.0.2.0/24"
  availability_zone = "us-west-2b"
}

resource "aws_vpc" "orders_vpc" {
  cidr_block = "10.0.0.0/16"
}
