resource "aws_glue_workflow" "nightly" {
  name        = "nightly"
  description = "Cleans and joins the data of the day"
}
